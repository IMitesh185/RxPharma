"""Phones and other PCs: allowing them onto the shop network, pairing, listing, revoking.

Allowing phones and starting a pairing happen at this PC (the request must come from
127.0.0.1): whoever stands at the shop's own screen is the trust root. ``POST /pair``
is the one public endpoint on the shop network, and it needs a code that is shown
only on that screen, lives two minutes and works once.
"""
from __future__ import annotations

import json
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..contracts.envelopes import Command
from ..kernel import access, network
from ..kernel.devices import CODE_TTL_S
from ..kernel.stations import DEFAULT_STATION


class NetworkInput(BaseModel):
    enabled: bool
    port: int | None = Field(default=None, ge=1024, le=65535)


class PairingInput(BaseModel):
    kind: Literal["phone", "pc"] = "phone"
    station: str = Field(default=DEFAULT_STATION, pattern=r"^[A-Za-z0-9_-]{1,40}$")   # the screen a phone scans for


class PairInput(BaseModel):
    code: str = Field(min_length=8, max_length=64)
    name: str = Field(default="", max_length=60)      # "Ramesh's phone"
    owner: str = Field(default="", max_length=60)     # who carries it; actions are attributed to them


def _refuse(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"ok": False, "message": message})


def mount(app: FastAPI, container: dict) -> None:
    db = container["db"]
    registry = container["devices"]

    def lan():  # noqa: ANN202 - looked up per request, so the listener can be swapped (tests)
        return app.state.lan

    def at_this_pc(request: Request) -> bool:
        return access.is_local(access.client_host(request))

    def shop_pc(request: Request) -> bool:
        device = getattr(request.state, "device", None)
        return at_this_pc(request) or (device is not None and device["scope"] == "station")

    def audit(name: str, device: dict, request: Request) -> None:
        container["command_bus"].dispatch(Command(
            name=name, correlation=f"{name}-{device['deviceId']}",
            payload={k: device.get(k, "") for k in ("deviceId", "name", "kind", "owner")},
            device=device["deviceId"],
        ))

    @app.get("/network")
    def network_status(request: Request):
        if not shop_pc(request):
            return _refuse(403, "Only a shop PC can see this.")
        return lan().status()

    @app.post("/network")
    def network_set(data: NetworkInput, request: Request):
        if not at_this_pc(request):
            return _refuse(403, "Allow phones from the shop PC itself.")
        _, saved_port = network.load(db)
        if data.enabled:
            try:
                lan().start(data.port or saved_port)
            except OSError as exc:
                return _refuse(409, str(exc))
            network.save(db, True, data.port or saved_port)
        else:
            lan().stop()
            network.save(db, False)
        return lan().status()

    @app.post("/network/firewall")
    def network_firewall(request: Request):
        if not at_this_pc(request):
            return _refuse(403, "Fix the firewall from the shop PC itself.")
        _, saved_port = network.load(db)
        prompted = network.request_firewall_rule(lan().port or saved_port)
        return {"prompted": prompted, "message": "Approve the Windows prompt on this PC." if prompted
                else "Windows did not show the prompt. Ask whoever set up this PC to allow the port."}

    @app.post("/devices/pairing")
    def start_pairing(data: PairingInput, request: Request):
        if not shop_pc(request):
            return _refuse(403, "Start pairing from a shop PC.")
        if not lan().running:
            return _refuse(409, "Allow phones on this PC first.")
        status = lan().status()
        code = container["pairing_codes"].issue(data.kind, data.station)
        qr = {"rx": 1, "server": status["serverName"], "hosts": status["hosts"], "port": status["port"],
              "cert": status["certSha256"], "code": code, "kind": data.kind, "station": data.station}
        return JSONResponse(headers={"Cache-Control": "no-store"}, content={
            "code": code, "expiresIn": CODE_TTL_S, "qr": json.dumps(qr, separators=(",", ":")),
        })

    @app.post("/pair")
    def pair(data: PairInput, request: Request):
        host = access.client_host(request)
        limiter = container["pair_limiter"]
        remaining = limiter.locked_for(host)
        if remaining > 0:
            return JSONResponse(status_code=429, headers={"Retry-After": str(int(remaining) + 1)},
                                content={"ok": False, "message": "Too many attempts. Try again later."})
        taken = container["pairing_codes"].take(data.code)
        if taken is None:
            limiter.record_failure(host)
            return _refuse(401, "This pairing code is wrong or has expired. Show a new one on the PC.")
        kind, station = taken
        limiter.record_success(host)
        device_id = container["idgen"].uuid7()
        key = registry.pair(device_id, kind, data.name, data.owner)
        container["station_links"].link(device_id, station)
        device = registry.get(device_id)
        audit("device.recordPaired", device, request)
        return JSONResponse(headers={"Cache-Control": "no-store"}, content={
            "deviceId": device_id, "key": key, "kind": kind, "scope": device["scope"], "station": station,
            "name": device["name"], "owner": device["owner"], "server": network.server_name(),
        })

    @app.get("/me")
    def me(request: Request):
        device = getattr(request.state, "device", None)
        if device is not None:
            return device
        return {"local": at_this_pc(request)}

    @app.get("/devices")
    def list_devices(request: Request):
        if not shop_pc(request):
            return _refuse(403, "Only a shop PC can see this.")
        return registry.all()

    @app.post("/devices/{device_id}/revoke")
    def revoke(device_id: str, request: Request):
        if not shop_pc(request):
            return _refuse(403, "Remove devices from a shop PC.")
        device = registry.get(device_id)
        if device is None:
            return _refuse(404, "No such device.")
        changed = registry.revoke(device_id)
        if changed:
            audit("device.recordRevoked", device, request)
        return {"ok": True, "revoked": True, "changed": changed}
