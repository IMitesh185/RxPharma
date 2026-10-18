"""Voice from a phone: the phone posts what it heard, the shop PC's counter takes it.

`POST /voice/heard`   a paired phone (or this PC): the words, their language and the engine's other readings.
`GET  /voice/next`    the shop PC only: the oldest words not yet taken for its station, or nothing.

The words are only ever shown for the pharmacist to confirm at the PC. Nothing here reaches a bill or stock.
"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..kernel import access
from ..kernel.stations import DEFAULT_STATION
from ..kernel.voice_inbox import LANGS, MAX_ALTERNATIVES, MAX_TEXT


class HeardInput(BaseModel):
    utteranceId: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")
    text: str = Field(min_length=1, max_length=MAX_TEXT)
    lang: str = Field(default="hi-IN", max_length=10)
    alternatives: list[str] = Field(default_factory=list, max_length=MAX_ALTERNATIVES)


def _refuse(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"ok": False, "message": message})


def mount(app: FastAPI, container: dict) -> None:
    inbox = container["voice_inbox"]
    links = container["station_links"]
    changes = container["changes"]

    def shop_pc(request: Request) -> bool:
        device = getattr(request.state, "device", None)
        if device is not None:
            return device["scope"] == "station"
        return access.is_local(access.client_host(request))

    def station_of(request: Request) -> str:
        device = getattr(request.state, "device", None)
        return links.station_of(device["deviceId"]) if device else DEFAULT_STATION

    @app.post("/voice/heard")
    def heard(data: HeardInput, request: Request):
        text = " ".join(data.text.split())
        if not text:
            return _refuse(422, "Nothing was heard.")
        if data.lang not in LANGS:
            return _refuse(422, "The language must be hi-IN, mr-IN or en-IN.")
        others = [" ".join(a.split())[:MAX_TEXT] for a in data.alternatives]
        others = [a for a in dict.fromkeys(others) if a and a != text]
        device = getattr(request.state, "device", None)
        who = device["deviceId"] if device else "this-pc"
        station = station_of(request)
        outcome = inbox.put(station, who, data.utteranceId, text, data.lang, others)
        if outcome == "too_fast":
            return _refuse(429, "Too many requests. Wait a moment.")
        if outcome == "queued":
            changes.announce("voice", station, "Heard", device=who)
        return {"ok": True, "state": outcome}

    @app.get("/voice/next")
    def next_heard(request: Request):
        if not shop_pc(request):
            return _refuse(403, "Only a shop PC can take what a phone heard.")
        return {"item": inbox.take(station_of(request))}
