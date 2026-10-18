"""Who is working on which receiving bill right now, and what each phone still has
to send. In memory only: it is about the last minute, not the record.

Phones report every few seconds while they are on a bill. Add to stock waits while
a phone still holds scans for that bill it has not sent yet (a flaky Wi-Fi moment),
so the accepted bill never misses a strip that was already photographed.
"""
from __future__ import annotations

import threading
import time

_STALE_S = 60.0          # a device not heard from for this long has left the bill
_HOLDS_S = 30.0          # unsent scans count only if reported this recently


class PresenceBoard:
    def __init__(self, clock=time.monotonic) -> None:  # noqa: ANN001
        self._clock = clock
        self._lock = threading.Lock()
        self._by_receipt: dict[str, dict[str, dict]] = {}

    def report(self, receipt_id: str, device: dict, line_id: str = "", queued: int = 0) -> bool:
        """Record where a device is; whether anything others should see changed."""
        with self._lock:
            entries = self._by_receipt.setdefault(receipt_id, {})
            before = entries.get(device["deviceId"])
            entries[device["deviceId"]] = {
                "deviceId": device["deviceId"], "name": device.get("name", ""), "owner": device.get("owner", ""),
                "lineId": line_id, "queued": max(0, int(queued)), "seen": self._clock(),
            }
            return before is None or before["lineId"] != line_id or before["queued"] != max(0, int(queued))

    def leave(self, receipt_id: str, device_id: str) -> bool:
        with self._lock:
            return self._by_receipt.get(receipt_id, {}).pop(device_id, None) is not None

    def on(self, receipt_id: str) -> list[dict]:
        now = self._clock()
        with self._lock:
            entries = self._by_receipt.get(receipt_id, {})
            for device_id in [d for d, e in entries.items() if now - e["seen"] > _STALE_S]:
                entries.pop(device_id)
            return [{**{k: v for k, v in e.items() if k != "seen"}, "seenSecondsAgo": round(now - e["seen"], 1),
                     "holdsUnsent": e["queued"] > 0 and now - e["seen"] <= _HOLDS_S}
                    for e in entries.values()]


class GetPresenceQuery:
    """`receiving.getPresence {receiptId}` — devices on this bill now."""

    name = "receiving.getPresence"

    def __init__(self, board: PresenceBoard) -> None:
        self._board = board

    def read(self, params: dict, session) -> list[dict]:  # noqa: ANN001
        return self._board.on(params.get("receiptId") or "")
