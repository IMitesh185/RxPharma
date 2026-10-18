"""Stations: a PC screen (the Counter, or a receiving bill) that a paired phone scans for.

The screen says what it is doing (``mode``) and the phone asks. A scan the phone takes
becomes a *result* queued for that station; the screen applies it and acknowledges it.
A result stays queued until acknowledged, so a screen that was busy, reloaded or briefly
disconnected still gets every scan - and each scan id is delivered once, so a phone
that resends after a dropped connection never makes a second result.

State and queues live in memory: they are about the last few minutes at one counter,
not the record. Receiving scans are recorded in the event log by the command bus; this
board only carries the notice that they arrived. Which station a phone belongs to is
stored (``sys_station_links``) so it survives a restart.
"""
from __future__ import annotations

import re
import threading
import time
from collections import deque

from sqlalchemy import String, select
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, Database

DEFAULT_STATION = "main"
MODES = ("idle", "counter", "receiving")
STALE_S = 90.0            # a screen not heard from for this long is idle
PHONE_SEEN_S = 120.0      # a phone counts as connected if it spoke this recently
KEEP = 500
KEEP_S = 6 * 3600.0
_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def valid_station(station: str) -> bool:
    return bool(_ID.match(station or ""))


class StationLinkRow(Base):
    """Which station a paired phone belongs to."""

    __tablename__ = "sys_station_links"

    device_id: Mapped[str] = mapped_column(String, primary_key=True)
    station_id: Mapped[str] = mapped_column(String, default=DEFAULT_STATION)


class StationLinks:
    def __init__(self, db: Database) -> None:
        self._db = db
        self._lock = threading.Lock()
        with db.session() as s:
            self._cache = {r.device_id: r.station_id for r in s.scalars(select(StationLinkRow))}

    def link(self, device_id: str, station: str) -> None:
        with self._lock, self._db.begin() as s:
            row = s.get(StationLinkRow, device_id)
            if row is None:
                s.add(StationLinkRow(device_id=device_id, station_id=station))
            else:
                row.station_id = station
            self._cache[device_id] = station

    def station_of(self, device_id: str) -> str:
        return self._cache.get(device_id, DEFAULT_STATION)


class StationBoard:
    def __init__(self, clock=time.monotonic, wall=time.time) -> None:  # noqa: ANN001
        self._clock = clock
        self._wall = wall
        self._lock = threading.Lock()
        self._states: dict[str, dict] = {}
        self._phones: dict[str, dict[str, float]] = {}
        self._queues: dict[str, deque] = {}
        self._answers: dict[str, tuple[float, dict]] = {}
        self._seq = 0

    # -- what a screen is doing ------------------------------------------------
    def set_state(self, station: str, mode: str, name: str = "", sale_id: str = "", receipt_id: str = "") -> bool:
        """Record what the screen is on; whether anything a phone would notice changed."""
        if mode not in MODES:
            raise ValueError("mode must be idle, counter or receiving")
        with self._lock:
            before = self._view_locked(station)
            self._states[station] = {
                "mode": mode, "name": name.strip()[:60], "saleId": sale_id if mode == "counter" else "",
                "receiptId": receipt_id if mode == "receiving" else "", "seen": self._clock(),
                "updatedAt": self._wall(),
            }
            after = self._view_locked(station)
        keys = ("mode", "saleId", "receiptId", "active", "name")
        return any(before[k] != after[k] for k in keys)

    def state(self, station: str) -> dict:
        with self._lock:
            return self._view_locked(station)

    def all(self) -> list[dict]:
        with self._lock:
            names = sorted(set(self._states) | set(self._phones))
            return [self._view_locked(n) for n in names]

    def _view_locked(self, station: str) -> dict:
        now = self._clock()
        entry = self._states.get(station)
        active = bool(entry) and now - entry["seen"] <= STALE_S
        phones = self._phones.get(station, {})
        for device_id in [d for d, seen in phones.items() if now - seen > PHONE_SEEN_S]:
            phones.pop(device_id)
        mode = entry["mode"] if active else "idle"
        return {
            "station": station, "name": (entry or {}).get("name", "") or station, "mode": mode,
            "saleId": entry["saleId"] if active else "", "receiptId": entry["receiptId"] if active else "",
            "active": active and mode != "idle", "updatedAt": _iso((entry or {}).get("updatedAt")),
            "phones": len(phones),
        }

    def note_phone(self, station: str, device_id: str) -> bool:
        """A phone spoke; whether it is newly connected."""
        with self._lock:
            phones = self._phones.setdefault(station, {})
            fresh = device_id not in phones
            phones[device_id] = self._clock()
            return fresh

    # -- scans on their way to the screen --------------------------------------
    def answer(self, scan_id: str) -> dict | None:
        """What a scan id was answered with the first time, for a resend."""
        with self._lock:
            hit = self._answers.get(scan_id)
            return hit[1] if hit else None

    def remember(self, scan_id: str, answer: dict) -> None:
        with self._lock:
            self._answers[scan_id] = (self._clock(), answer)
            self._trim_locked()

    def deliver(self, station: str, kind: str, scan_id: str, device: dict, payload: dict) -> dict | None:
        """Queue a result for the station's screen; None when this scan was already queued."""
        with self._lock:
            queue = self._queues.setdefault(station, deque())
            if any(r["scanId"] == scan_id and r["kind"] == kind for r in queue):
                return None
            self._seq += 1
            result = {
                "seq": self._seq, "kind": kind, "scanId": scan_id, "station": station,
                "at": _iso(self._wall()), "deviceId": device.get("deviceId", ""),
                "deviceName": device.get("name", ""), "payload": payload, "stamp": self._clock(),
            }
            queue.append(result)
            while len(queue) > KEEP:
                queue.popleft()
            return _public(result)

    def update(self, station: str, kind: str, scan_id: str, payload: dict) -> dict | None:
        """Replace the payload of a queued result that is not yet acknowledged (a slot
        that went from pending to read)."""
        with self._lock:
            for r in self._queues.get(station, ()):
                if r["scanId"] == scan_id and r["kind"] == kind:
                    r["payload"] = payload
                    return _public(r)
        return None

    def results(self, station: str, after: int = 0) -> dict:
        with self._lock:
            self._trim_locked()
            queue = self._queues.get(station, ())
            return {"latest": self._seq, "results": [_public(r) for r in queue if r["seq"] > after]}

    def ack(self, station: str, up_to: int) -> int:
        with self._lock:
            queue = self._queues.get(station)
            if not queue:
                return 0
            kept = deque(r for r in queue if r["seq"] > up_to)
            gone = len(queue) - len(kept)
            self._queues[station] = kept
            return gone

    def _trim_locked(self) -> None:
        now = self._clock()
        for queue in self._queues.values():
            while queue and now - queue[0]["stamp"] > KEEP_S:
                queue.popleft()
        for scan_id in [s for s, (at, _) in self._answers.items() if now - at > KEEP_S]:
            self._answers.pop(scan_id)


def _public(result: dict) -> dict:
    return {k: v for k, v in result.items() if k != "stamp"}


def _iso(epoch: float | None) -> str:
    if not epoch:
        return ""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(epoch)) + "Z"
