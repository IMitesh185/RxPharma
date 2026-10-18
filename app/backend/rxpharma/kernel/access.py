"""Shop passcode + session tokens — the gate for anything that is not this machine.

The backend has always bound to localhost, so being on the box WAS the credential.
The moment it is reachable from the shop network (a second station, or a phone used
as a camera) that stops being true, so a caller from anywhere else must present a
token earned with the shop passcode.

Deliberately fail-closed: with no passcode set, a request from off-machine is
refused outright rather than waved through. Loopback keeps working untouched, so
the existing desktop shell and the local tests are unaffected.

The passcode itself is never stored — only a salted PBKDF2 hash — and it never
appears in an event, a projection or a log. Tokens live in memory only, so a
restart ends every session.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

_ITERATIONS = 240_000          # PBKDF2-HMAC-SHA256 rounds; a passcode is short, so buy time
_TOKEN_TTL = 12 * 60 * 60      # one working day, then sign in again
_MAX_FAILS = 5                 # failed attempts from one address before it waits
_LOCKOUT = 60.0                # seconds, doubling each further failure

# A request that never left the machine. "testclient" is Starlette's in-process
# transport, which cannot be reached over a network.
_LOCAL = {"127.0.0.1", "::1", "localhost", "testclient"}


class AccessRow(Base):
    """The shop passcode, salted and hashed. One row; operational state, not an event."""

    __tablename__ = "sys_access"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="main")
    salt: Mapped[str] = mapped_column(String, nullable=False)
    digest: Mapped[str] = mapped_column(String, nullable=False)
    iterations: Mapped[int] = mapped_column(Integer, nullable=False, default=_ITERATIONS)
    set_at: Mapped[str] = mapped_column(String, nullable=False, default="")


def _hash(passcode: str, salt: bytes, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", passcode.encode("utf-8"), salt, iterations).hex()


def set_passcode(db, passcode: str, at: str = "") -> None:  # noqa: ANN001
    """Set (or replace) the shop passcode. Called from a local CLI so the secret is
    typed by the pharmacist and never travels."""
    if len(passcode or "") < 6:
        raise ValueError("passcode must be at least 6 characters")
    salt = secrets.token_bytes(16)
    with db.begin() as s:
        row = s.get(AccessRow, "main")
        if row is None:
            row = AccessRow(id="main")
            s.add(row)
        row.salt = salt.hex()
        row.digest = _hash(passcode, salt, _ITERATIONS)
        row.iterations = _ITERATIONS
        row.set_at = at


def is_configured(db) -> bool:  # noqa: ANN001
    with db.session() as s:
        return s.get(AccessRow, "main") is not None


def verify_passcode(db, passcode: str) -> bool:  # noqa: ANN001
    with db.session() as s:
        row = s.get(AccessRow, "main")
    if row is None:
        return False
    got = _hash(passcode or "", bytes.fromhex(row.salt), row.iterations)
    return hmac.compare_digest(got, row.digest)     # constant time, no early exit


class TokenStore:
    """Live sessions, in memory. Nothing to clean up on disk and a restart signs
    everyone out — which for a shop terminal is the behaviour you want."""

    def __init__(self, ttl: float = _TOKEN_TTL) -> None:
        self._ttl = ttl
        self._tokens: dict[str, float] = {}
        self._lock = threading.Lock()

    def issue(self) -> tuple[str, int]:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._tokens[token] = time.time() + self._ttl
        return token, int(self._ttl)

    def check(self, token: str | None) -> bool:
        if not token:
            return False
        now = time.time()
        with self._lock:
            expiry = self._tokens.get(token)
            if expiry is None:
                return False
            if expiry < now:
                self._tokens.pop(token, None)
                return False
            return True

    def revoke(self, token: str | None) -> None:
        if token:
            with self._lock:
                self._tokens.pop(token, None)


class AttemptLimiter:
    """Slows a passcode guesser down. A short passcode is only safe if it cannot be
    tried thousands of times, so each failure from an address widens the wait."""

    def __init__(self, max_fails: int = _MAX_FAILS, lockout: float = _LOCKOUT) -> None:
        self._max = max_fails
        self._lockout = lockout
        self._state: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def locked_for(self, who: str) -> float:
        with self._lock:
            fails, until = self._state.get(who, (0, 0.0))
        return max(0.0, until - time.time())

    def record_failure(self, who: str) -> None:
        with self._lock:
            fails, _ = self._state.get(who, (0, 0.0))
            fails += 1
            wait = 0.0
            if fails >= self._max:
                wait = self._lockout * (2 ** (fails - self._max))
            self._state[who] = (fails, time.time() + wait)

    def record_success(self, who: str) -> None:
        with self._lock:
            self._state.pop(who, None)


def is_local(host: str | None) -> bool:
    return (host or "") in _LOCAL


def client_host(request) -> str:  # noqa: ANN001
    client = getattr(request, "client", None)
    return getattr(client, "host", "") or ""


def bearer(request) -> str:  # noqa: ANN001
    header = request.headers.get("authorization", "")
    prefix = "bearer "
    return header[len(prefix):].strip() if header.lower().startswith(prefix) else ""


def host_binding() -> str:
    """Interface uvicorn listens on. Localhost unless the shop deliberately opens
    it up (a second station, or a phone used as the camera)."""
    return os.environ.get("RXPHARMA_HOST", "127.0.0.1")
