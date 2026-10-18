"""The station channel: a PC screen says what it is doing, a paired phone asks.

The Counter reports the bill that is open; the phone reads it (`/station/current`) so a
prescription photo it takes goes to that bill without anyone typing a number. A phone that
is told the PC is idle asks for a bill number instead. Nothing here reaches stock.
"""
from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..kernel import access
from ..kernel.stations import DEFAULT_STATION, valid_station

_THIS_PC = {"deviceId": "this-pc", "name": "This PC", "owner": "", "scope": "station"}


class StateInput(BaseModel):
    mode: Literal["idle", "counter", "receiving"]
    name: str = Field(default="", max_length=60)
    saleId: str = Field(default="", max_length=64)
    receiptId: str = Field(default="", max_length=64)


def _refuse(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"ok": False, "message": message})


def mount(app: FastAPI, container: dict) -> None:
    board = container["stations"]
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

    @app.put("/station/{station}/state")
    def put_state(station: str, data: StateInput, request: Request):
        if not shop_pc(request):
            return _refuse(403, "Only a shop PC can set what the screen is doing.")
        if not valid_station(station):
            return _refuse(422, "Station names are letters, digits, - and _ (up to 40).")
        changed = board.set_state(station, data.mode, data.name, data.saleId, data.receiptId)
        if changed:
            device = getattr(request.state, "device", None) or _THIS_PC
            changes.announce("station", station, "StateChanged", device=device["deviceId"])
        return {"ok": True, "state": board.state(station)}

    @app.get("/stations")
    def stations(request: Request):
        if not shop_pc(request):
            return _refuse(403, "Only a shop PC can see this.")
        return board.all()

    @app.get("/station/current")
    def current(request: Request):
        station = station_of(request)
        device = getattr(request.state, "device", None)
        if device is not None and board.note_phone(station, device["deviceId"]):
            changes.announce("station", station, "StateChanged", device=device["deviceId"])
        return board.state(station)
