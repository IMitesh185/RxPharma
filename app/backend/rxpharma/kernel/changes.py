"""Live change notices for every screen and phone (server-sent events).

After each command commits, the command bus publishes one small notice per event -
what changed (aggregate, id, event type), who changed it (device) and a sequence
number - never the data itself. A screen showing receipt R subscribes to
``receipt:R``; when a notice arrives it refetches what it shows. Notices carry no
amounts or names, so a phone limited to receiving topics learns nothing else.

Sequence numbers start from the wall clock at process start, so they only ever grow,
even across a restart. A client that reconnects with ``Last-Event-ID`` gets what it
missed from a short in-memory history, or a ``reset`` (reload everything) when the
gap is older than that history.
"""
from __future__ import annotations

import asyncio
import threading
import time
from collections import deque

from .event_store import EventRow

_KEEP = 2000                  # recent notices kept for clients that reconnect
_QUEUE_LIMIT = 1000           # a client this far behind is told to reload instead
_LINK_FIELDS = ("receiptId", "invoiceId", "saleId", "lineId", "batchId", "productId", "medId", "scanId")

# The topics a phone (scanner scope) may follow.
SCANNER_TOPICS = ("receipt", "invoice", "discrepancy", "scan", "station")


def _topics(aggregate: str, aggregate_id: str, payload: dict) -> list[str]:
    topics = [aggregate, f"{aggregate}:{aggregate_id}"]
    med = payload.get("productId") or payload.get("medId")
    if med:
        topics.append(f"med:{med}")
    receipt = payload.get("receiptId")
    if receipt and aggregate != "receipt":
        topics.append(f"receipt:{receipt}")
    return topics


def matches(wanted: list[str], topics: list[str]) -> bool:
    for w in wanted:
        if w == "*" or w in topics:
            return True
    return False


class Subscriber:
    def __init__(self, topics: list[str], loop: asyncio.AbstractEventLoop) -> None:
        self.topics = topics
        self.loop = loop
        self.queue: asyncio.Queue = asyncio.Queue()

    def offer(self, notices: list[dict]) -> None:
        wanted = [n for n in notices if matches(self.topics, n["topics"])]
        if wanted:
            self.loop.call_soon_threadsafe(self._put, wanted)

    def reset(self) -> None:
        self.loop.call_soon_threadsafe(self._put, [{"reset": True}])

    def _put(self, items: list[dict]) -> None:
        if self.queue.qsize() > _QUEUE_LIMIT:      # hopelessly behind: start again cleanly
            while not self.queue.empty():
                self.queue.get_nowait()
            self.queue.put_nowait({"reset": True})
            return
        for item in items:
            self.queue.put_nowait(item)


class ChangeFeed:
    def __init__(self, keep: int = _KEEP) -> None:
        self._lock = threading.Lock()
        self._seq = int(time.time() * 1000)
        self._recent: deque[dict] = deque(maxlen=keep)
        self._subs: set[Subscriber] = set()

    @property
    def latest(self) -> int:
        with self._lock:
            return self._seq

    def publish(self, rows: list[EventRow]) -> None:
        import json

        notices = []
        with self._lock:
            for row in rows:
                payload = json.loads(row.payload)
                self._seq += 1
                notice = {
                    "seq": self._seq, "aggregate": row.aggregate, "id": row.aggregate_id,
                    "type": row.type, "hlc": row.hlc, "device": row.device or "",
                    "topics": _topics(row.aggregate, row.aggregate_id, payload),
                }
                for f in _LINK_FIELDS:
                    if payload.get(f):
                        notice[f] = payload[f]
                notices.append(notice)
                self._recent.append(notice)
            subs = list(self._subs)
        for sub in subs:
            sub.offer(notices)

    def announce(self, aggregate: str, aggregate_id: str, type_: str, device: str = "", **links: str) -> None:
        """A notice that is not an event: who is on a bill right now (presence)."""
        with self._lock:
            self._seq += 1
            notice = {"seq": self._seq, "aggregate": aggregate, "id": aggregate_id, "type": type_, "hlc": "",
                      "device": device, "topics": [aggregate, f"{aggregate}:{aggregate_id}"], **links}
            self._recent.append(notice)
            subs = list(self._subs)
        for sub in subs:
            sub.offer([notice])

    def subscribe(self, topics: list[str], after: int | None, loop: asyncio.AbstractEventLoop) -> Subscriber:
        sub = Subscriber(topics, loop)
        with self._lock:
            missed: list[dict] = []
            gap = False
            if after is not None and after < self._seq:
                oldest = self._recent[0]["seq"] if self._recent else self._seq + 1
                gap = after + 1 < oldest
                missed = [n for n in self._recent if n["seq"] > after]
            self._subs.add(sub)
        if gap:
            sub.reset()
        elif missed:
            sub.offer(missed)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        with self._lock:
            self._subs.discard(sub)

    @property
    def subscribers(self) -> int:
        with self._lock:
            return len(self._subs)
