"""``GET /events`` - live change notices as server-sent events.

``topics`` is a comma-separated list (``receipt:R``, ``receipt``, ``med:P`` or ``*``).
Notices arriving within ~300 ms are sent as one ``changes`` message, so a burst of
writes makes a screen refetch once, not fifty times. A comment line every 15 s keeps
the connection open through Wi-Fi power saving and lets dead clients be dropped.

``once=1`` turns the stream into a long poll: one batch (or nothing after ``wait``
seconds) and the response ends. Clients that cannot hold a stream open use that.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import FastAPI, Query as ApiQuery, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..kernel.changes import SCANNER_TOPICS

_COALESCE_S = 0.3
_HEARTBEAT_S = 15.0


def _message(event: str, data: object, event_id: int | None = None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


def mount(app: FastAPI, container: dict) -> None:
    feed = container["changes"]

    @app.get("/events")
    async def events(request: Request, topics: str = "*", after: int | None = None,
                     once: bool = False, wait: float = ApiQuery(_HEARTBEAT_S, ge=1, le=60)):
        wanted = [t.strip() for t in topics.split(",") if t.strip()] or ["*"]
        device = getattr(request.state, "device", None)
        if device is not None and device["scope"] == "scanner":
            mine = f"station:{container['station_links'].station_of(device['deviceId'])}"
            wanted = [t for t in wanted if t != "*" and t.split(":", 1)[0] in SCANNER_TOPICS
                      and (not t.startswith("station") or t == mine)]
            if not wanted:
                return JSONResponse(status_code=403, content={"ok": False, "message": "A phone can follow receiving only."})
        resume = request.headers.get("last-event-id", "")
        if after is None and resume.isdigit():
            after = int(resume)

        loop = asyncio.get_running_loop()
        sub = feed.subscribe(wanted, after, loop)

        async def stream():
            try:
                yield "retry: 2000\n\n"
                yield _message("hello", {"seq": feed.latest, "topics": wanted})
                while True:
                    try:
                        first = await asyncio.wait_for(sub.queue.get(), timeout=wait)
                    except asyncio.TimeoutError:
                        if once or await request.is_disconnected():
                            return
                        yield ": ping\n\n"
                        continue
                    batch = [first]
                    deadline = loop.time() + _COALESCE_S
                    while (left := deadline - loop.time()) > 0:
                        try:
                            batch.append(await asyncio.wait_for(sub.queue.get(), timeout=left))
                        except asyncio.TimeoutError:
                            break
                    if any(item.get("reset") for item in batch):
                        yield _message("reset", {"seq": feed.latest}, feed.latest)
                    else:
                        yield _message("changes", batch, batch[-1]["seq"])
                    if once:
                        return
            finally:
                feed.unsubscribe(sub)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache", "X-Accel-Buffering": "no",
        })
