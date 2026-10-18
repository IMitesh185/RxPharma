"""Paired devices: phones (and later other PCs) that work on this shop's server.

A device pairs once, by scanning a QR shown on a PC here. The QR carries a one-time
code valid for two minutes, the server's addresses and the SHA-256 of its
certificate, so the phone can find the server and know it is this shop's without
the internet. Pairing returns a device key - shown once, stored here only as a hash
- that the device sends with every request as ``Authorization: Device <key>``.

The key resolves on the server to the device and the person it belongs to, so every
action is attributed to them and never to what a request claims. A phone may only
do scanner work (``SCANNER_COMMANDS`` / ``SCANNER_QUERIES``). A lost phone is
revoked from any PC and its key stops working at once. Pairing survives restarts,
unlike the passcode sign-in tokens.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

from sqlalchemy import String, select
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, Database

CODE_TTL_S = 120
_MAX_LIVE_CODES = 5
_SEEN_EVERY_S = 60.0          # last-seen is written at most this often per device

# What a phone may do. Everything else it is refused, whatever it sends.
SCANNER_COMMANDS = frozenset({
    "receiving.verifyLine",
    "receiving.raiseDiscrepancy",
    "receiving.acceptGoods",
    "receiving.recordScan",
    "receiving.confirmScan",
    "receiving.discardScan",
    "receiving.setCount",
    "receiving.confirmLine",
})
SCANNER_QUERIES = frozenset({
    "receiving.getOpenReceipts",
    "receiving.getReceipt",
    "receiving.getInvoice",
    "receiving.getDiscrepancies",
    "receiving.getPresence",
    "receiving.getSummary",
    "inventory.getProduct",
    "inventory.resolveProduct",
    "inventory.identifyFromText",
    "inventory.getProductBatches",
})
# Non-command endpoints a phone may call (path prefixes).
SCANNER_PATHS = ("/command", "/query", "/me", "/health", "/events", "/receiving/", "/station/", "/prescriptions")

SCOPES = {"phone": "scanner", "pc": "station"}


class DeviceRow(Base):
    """A paired device. Operational state, not a business event: the key hash must
    never enter the immutable log (pairing and revoking are recorded there as
    events, without it)."""

    __tablename__ = "sys_devices"

    device_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, default="")
    kind: Mapped[str] = mapped_column(String, default="phone")       # phone | pc
    owner: Mapped[str] = mapped_column(String, default="")
    scope: Mapped[str] = mapped_column(String, default="scanner")    # scanner | station
    key_hash: Mapped[str] = mapped_column(String, default="")
    paired_at: Mapped[str] = mapped_column(String, default="")
    last_seen_at: Mapped[str] = mapped_column(String, default="")
    revoked_at: Mapped[str] = mapped_column(String, default="")


def _hash(secret: str) -> str:
    # The secret is 256 random bits, so a fast hash is enough: nothing to brute-force.
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _view(row: DeviceRow) -> dict:
    return {
        "deviceId": row.device_id, "name": row.name, "kind": row.kind, "owner": row.owner,
        "scope": row.scope, "pairedAt": row.paired_at, "lastSeenAt": row.last_seen_at,
        "revoked": bool(row.revoked_at), "revokedAt": row.revoked_at,
    }


class PairingCodes:
    """One-time pairing codes, in memory: a restart simply invalidates them."""

    def __init__(self, ttl: float = CODE_TTL_S, clock=time.monotonic) -> None:  # noqa: ANN001
        self._ttl = ttl
        self._clock = clock
        self._codes: dict[str, tuple[float, str, str]] = {}
        self._lock = threading.Lock()

    def issue(self, kind: str, station: str = "main") -> str:
        if kind not in SCOPES:
            raise ValueError("kind must be phone or pc")
        code = secrets.token_urlsafe(18)
        with self._lock:
            now = self._clock()
            self._codes = {c: v for c, v in self._codes.items() if v[0] > now}
            while len(self._codes) >= _MAX_LIVE_CODES:          # oldest first
                self._codes.pop(min(self._codes, key=lambda c: self._codes[c][0]))
            self._codes[code] = (now + self._ttl, kind, station)
        return code

    def take(self, code: str) -> tuple[str, str] | None:
        """The (kind, station) the code was issued for, once; None if unknown or expired."""
        with self._lock:
            entry = self._codes.pop(code or "", None)
        if entry is None or entry[0] <= self._clock():
            return None
        return entry[1], entry[2]

    def redeem(self, code: str) -> str | None:
        """The device kind the code was issued for, once; None if unknown or expired."""
        got = self.take(code)
        return got[0] if got else None


class DeviceRegistry:
    def __init__(self, db: Database, clock) -> None:  # noqa: ANN001
        self._db = db
        self._clock = clock            # kernel Clock: wall time for the record
        self._lock = threading.Lock()
        self._seen: dict[str, float] = {}
        with db.session() as s:
            self._cache = {r.device_id: r for r in s.execute(select(DeviceRow)).scalars()}
            for r in self._cache.values():
                s.expunge(r)

    def pair(self, device_id: str, kind: str, name: str, owner: str) -> str:
        """Record a newly paired device and return its key (the only time it exists
        in clear)."""
        secret = secrets.token_urlsafe(32)
        row = DeviceRow(device_id=device_id, name=name.strip()[:60] or "Phone", kind=kind,
                        owner=owner.strip()[:60], scope=SCOPES[kind], key_hash=_hash(secret),
                        paired_at=self._clock.wall_iso(), last_seen_at=self._clock.wall_iso())
        with self._lock, self._db.begin() as s:
            s.add(row)
            s.flush()
            s.expunge(row)
            self._cache[device_id] = row
        return f"{device_id}.{secret}"

    def resolve(self, key: str | None) -> dict | None:
        """The device a key belongs to, or None (unknown, wrong secret or revoked)."""
        if not key or "." not in key:
            return None
        device_id, secret = key.split(".", 1)
        row = self._cache.get(device_id)
        if row is None or row.revoked_at or not hmac.compare_digest(row.key_hash, _hash(secret)):
            return None
        self._touch(row)
        return _view(row)

    def _touch(self, row: DeviceRow) -> None:
        now = time.monotonic()
        if now - self._seen.get(row.device_id, float("-inf")) < _SEEN_EVERY_S:
            return
        self._seen[row.device_id] = now
        row.last_seen_at = self._clock.wall_iso()
        try:
            with self._db.begin() as s:
                stored = s.get(DeviceRow, row.device_id)
                if stored is not None:
                    stored.last_seen_at = row.last_seen_at
        except Exception:
            pass                       # last-seen is a convenience; never fail a request over it

    def revoke(self, device_id: str) -> bool:
        with self._lock:
            row = self._cache.get(device_id)
            if row is None or row.revoked_at:
                return False
            when = self._clock.wall_iso()
            with self._db.begin() as s:
                stored = s.get(DeviceRow, device_id)
                if stored is not None:
                    stored.revoked_at = when
            row.revoked_at = when
            return True

    def get(self, device_id: str) -> dict | None:
        row = self._cache.get(device_id)
        return _view(row) if row is not None else None

    def all(self) -> list[dict]:
        return [_view(r) for r in sorted(self._cache.values(), key=lambda r: r.paired_at)]


def device_key(authorization: str | None) -> str | None:
    """The key from an ``Authorization: Device <key>`` header, if that is what it is."""
    value = (authorization or "").strip()
    prefix = "device "
    return value[len(prefix):].strip() if value.lower().startswith(prefix) else None


def scanner_may_call(path: str) -> bool:
    return path.startswith(SCANNER_PATHS)
