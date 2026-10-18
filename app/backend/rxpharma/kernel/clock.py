"""Deterministic time, identity, randomness — injected ports (ADR-003).

No handler calls the system clock / uuid directly; everything flows through
these so runs are reproducible and testable.
"""
from __future__ import annotations

import datetime as _dt
import random
import threading
import time
import uuid
from typing import Callable, Optional


class Rng:
    """Injectable randomness. Seed for deterministic tests; else system entropy."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._r = random.Random(seed) if seed is not None else random.SystemRandom()

    def bytes(self, n: int) -> bytes:
        return bytes(self._r.getrandbits(8) for _ in range(n))


class Clock:
    """Hybrid Logical Clock (ADR-013) + wall time. `hlc()` returns a strictly
    monotonic, sortable string `<ms13>.<counter6>.<node>`."""

    def __init__(self, node_id: str = "node-0", time_ms: Optional[Callable[[], int]] = None) -> None:
        self._node = node_id
        self._time_ms = time_ms or (lambda: int(time.time() * 1000))
        self._last_ms = 0
        self._counter = 0
        self._lock = threading.Lock()

    def wall_iso(self) -> str:
        ms = self._time_ms()
        return _dt.datetime.fromtimestamp(ms / 1000, tz=_dt.timezone.utc).isoformat()

    def hlc(self) -> str:
        with self._lock:
            now = self._time_ms()
            if now > self._last_ms:
                self._last_ms = now
                self._counter = 0
            else:
                self._counter += 1
            return f"{self._last_ms:013d}.{self._counter:06d}.{self._node}"


class IdGen:
    """UUIDv7 (RFC 9562) minted from injected time + rng — time-ordered ids."""

    def __init__(self, rng: Rng, time_ms: Optional[Callable[[], int]] = None) -> None:
        self._rng = rng
        self._time_ms = time_ms or (lambda: int(time.time() * 1000))

    def uuid7(self) -> str:
        ms = self._time_ms() & ((1 << 48) - 1)
        rand = self._rng.bytes(10)
        b = bytearray(16)
        b[0] = (ms >> 40) & 0xFF
        b[1] = (ms >> 32) & 0xFF
        b[2] = (ms >> 24) & 0xFF
        b[3] = (ms >> 16) & 0xFF
        b[4] = (ms >> 8) & 0xFF
        b[5] = ms & 0xFF
        b[6] = 0x70 | (rand[0] & 0x0F)   # version 7
        b[7] = rand[1]
        b[8] = 0x80 | (rand[2] & 0x3F)   # variant 10xx
        b[9] = rand[3]
        b[10:16] = rand[4:10]
        return str(uuid.UUID(bytes=bytes(b)))
