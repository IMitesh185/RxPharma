"""Words a phone heard, on their way to the shop PC's counter screen.

A paired phone listens (on the phone), turns speech into text, and posts the text here. The PC counter takes it and
shows it as "heard -> understood", waiting for the pharmacist, exactly as if it had been said at the PC. So the phone
can only ever *suggest words*: nothing is added to a bill, and no stock moves, from here.

It is a short-lived mailbox, in memory on purpose. Words that nobody took within two minutes mean the counter was
not there to hear them, and acting on them later would be a mistake; a restart loses them, which is the same.
"""
from __future__ import annotations

import threading
import time
from collections import deque

TTL_S = 120.0
KEEP = 20                      # per station
MAX_TEXT = 300
MAX_ALTERNATIVES = 5
PER_MINUTE = 40                # per device: a person speaks far slower than this
LANGS = ("hi-IN", "mr-IN", "en-IN")


class VoiceInbox:
    def __init__(self, clock=time.monotonic) -> None:  # noqa: ANN001
        self._clock = clock
        self._lock = threading.Lock()
        self._items: dict[str, deque[dict]] = {}
        self._seen: dict[str, float] = {}                 # utterance id -> when, so a resent request is one
        self._rate: dict[str, deque[float]] = {}

    def _prune(self, now: float) -> None:
        for station, items in self._items.items():
            while items and now - items[0]["at"] > TTL_S:
                items.popleft()
        for key in [k for k, t in self._seen.items() if now - t > TTL_S * 2]:
            del self._seen[key]

    def put(self, station: str, device: str, utterance_id: str, text: str, lang: str, alternatives: list[str]) -> str:
        """"queued", "duplicate" (already received), or "too_fast"."""
        now = self._clock()
        with self._lock:
            self._prune(now)
            if utterance_id in self._seen:
                return "duplicate"
            window = self._rate.setdefault(device, deque())
            while window and now - window[0] > 60:
                window.popleft()
            if len(window) >= PER_MINUTE:
                return "too_fast"
            window.append(now)
            self._seen[utterance_id] = now
            queue = self._items.setdefault(station, deque(maxlen=KEEP))
            queue.append({"utteranceId": utterance_id, "text": text, "lang": lang, "alternatives": alternatives,
                          "device": device, "at": now})
            return "queued"

    def take(self, station: str) -> dict | None:
        """The oldest words not yet taken, or None. Taken once: two open screens do not both act on them."""
        now = self._clock()
        with self._lock:
            self._prune(now)
            queue = self._items.get(station)
            if not queue:
                return None
            item = queue.popleft()
            return {k: v for k, v in item.items() if k != "at"}

    def waiting(self, station: str) -> int:
        with self._lock:
            self._prune(self._clock())
            return len(self._items.get(station, ()))
