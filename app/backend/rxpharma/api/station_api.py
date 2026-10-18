"""The station channel: a PC screen says what it is doing, a paired phone scans for it.

PC side (a shop PC only): report the screen's mode, collect the scans that arrived and
acknowledge them. Phone side: ask what the screen is doing, send a scan (one strip, or a
photograph of the marker mat) and follow a mat's progress. What a scan is *for* is decided
here from the screen's mode - the phone never says. Nothing here reaches stock: counter
results are answers the cashier applies, receiving scans are proposals a person confirms.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Literal
from urllib.parse import unquote

from fastapi import FastAPI, Query as ApiQuery, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from ..contexts.mailbox.reading import ReaderBusy, ReaderUnavailable
from ..contexts.receiving import mat as matlib
from ..contexts.receiving.mat_service import valid_mat_id
from ..kernel import access
from ..kernel.stations import DEFAULT_STATION, valid_station
from .receiving_api import ScanUpload

_MAT_MAX = 40 * 1024 * 1024
_SCAN_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
_THIS_PC = {"deviceId": "this-pc", "name": "This PC", "owner": "", "scope": "station"}


class StateInput(BaseModel):
    mode: Literal["idle", "counter", "receiving"]
    name: str = Field(default="", max_length=60)
    saleId: str = Field(default="", max_length=64)
    receiptId: str = Field(default="", max_length=64)


class AckInput(BaseModel):
    upTo: int = Field(ge=0)


class StationScan(BaseModel):
    scanId: str = Field(min_length=8, max_length=64)
    text: str = Field(default="", max_length=20000)
    photo: str = Field(default="", max_length=(1536 * 1024 * 4) // 3 + 8)
    takenAt: str = Field(default="", max_length=40)
    meta: dict | None = None


def _refuse(status: int, message: str, code: str = "") -> JSONResponse:
    body = {"ok": False, "message": message}
    if code:
        body["code"] = code
    return JSONResponse(status_code=status, content=body)


def _idle() -> JSONResponse:
    return _refuse(409, "The PC is not on the Counter or a receiving bill right now.", "STATION_IDLE")


def mount(app: FastAPI, container: dict) -> None:
    board = container["stations"]
    links = container["station_links"]
    changes = container["changes"]
    mats = container["mats"]

    def device_of(request: Request) -> dict:
        return getattr(request.state, "device", None) or _THIS_PC

    def shop_pc(request: Request) -> bool:
        device = getattr(request.state, "device", None)
        if device is not None:
            return device["scope"] == "station"
        return access.is_local(access.client_host(request))

    def station_of(request: Request) -> str:
        device = getattr(request.state, "device", None)
        return links.station_of(device["deviceId"]) if device else DEFAULT_STATION

    def touch(request: Request, station: str) -> None:
        device = getattr(request.state, "device", None)
        if device is not None and board.note_phone(station, device["deviceId"]):
            changes.announce("station", station, "StateChanged", device=device["deviceId"])

    # -- the PC screen ---------------------------------------------------------------
    @app.put("/station/{station}/state")
    def put_state(station: str, data: StateInput, request: Request):
        if not shop_pc(request):
            return _refuse(403, "Only a shop PC can set what the screen is doing.")
        if not valid_station(station):
            return _refuse(422, "Station names are letters, digits, - and _ (up to 40).")
        changed = board.set_state(station, data.mode, data.name, data.saleId, data.receiptId)
        if changed:
            changes.announce("station", station, "StateChanged", device=device_of(request)["deviceId"])
        return {"ok": True, "state": board.state(station)}

    @app.get("/station/{station}/results")
    def get_results(station: str, request: Request, after: int = ApiQuery(0, ge=0)):
        if not shop_pc(request):
            return _refuse(403, "Only a shop PC can collect scans.")
        return board.results(station, after)

    @app.post("/station/{station}/ack")
    def ack(station: str, data: AckInput, request: Request):
        if not shop_pc(request):
            return _refuse(403, "Only a shop PC can acknowledge scans.")
        board.ack(station, data.upTo)
        return {"ok": True}

    @app.get("/stations")
    def stations(request: Request):
        if not shop_pc(request):
            return _refuse(403, "Only a shop PC can see this.")
        return board.all()

    # -- the phone ---------------------------------------------------------------------
    @app.get("/station/current")
    def current(request: Request):
        station = station_of(request)
        touch(request, station)
        return board.state(station)

    @app.post("/station/scan")
    async def scan(data: StationScan, request: Request):
        if not _SCAN_ID.match(data.scanId):
            return _refuse(422, "scan ids are 8-64 letters, digits and -")
        station = station_of(request)
        touch(request, station)
        state = board.state(station)
        if not state["active"]:
            return _idle()
        device = device_of(request)
        meta = data.meta if isinstance(data.meta, dict) else None
        if state["mode"] == "counter":
            return await run_in_threadpool(_counter_scan, station, data, meta, device)
        return await run_in_threadpool(_receiving_scan, station, state, data, meta, device, request)

    def _counter_scan(station: str, data: StationScan, meta: dict | None, device: dict):
        earlier = board.answer(data.scanId)
        if earlier is not None:
            return {**earlier, "duplicate": True}
        svc = container["strip_reader"]
        container["latency"].mark_counter_activity()
        source = "phone"
        try:
            if data.text.strip():
                result = svc.read_text(data.text)
            elif data.photo:
                import base64
                import binascii
                try:
                    photo = base64.b64decode(data.photo, validate=True)
                except (binascii.Error, ValueError):
                    return _refuse(400, "the photo is not valid base64")
                if not photo.startswith(b"\xff\xd8"):
                    return _refuse(400, "send the photo as a JPEG of up to 1.5 MB")
                result = svc.read(photo)
                source = "pc"
            else:
                return _refuse(422, "send what the phone read, or a photo")
        except (ReaderBusy, ReaderUnavailable) as exc:
            return _refuse(503, str(exc), "READER_BUSY" if isinstance(exc, ReaderBusy) else "READER_UNAVAILABLE")
        result["source"] = source
        answer = {"scanId": data.scanId, "mode": "counter", "duplicate": False, "result": result}
        board.remember(data.scanId, answer)
        queued = board.deliver(station, "counter", data.scanId, device, result)
        if queued is not None:
            changes.announce("station", station, "ScanResult", device=device["deviceId"], scanId=data.scanId)
        if meta and meta.get("trial"):
            _log_trial("counter", meta, data, result.get("rawText", ""), result.get("verdict", ""), result, device)
        return answer

    def _receiving_scan(station: str, state: dict, data: StationScan, meta: dict | None, device: dict, request: Request):
        upload = ScanUpload(scanId=data.scanId, receiptId=state["receiptId"], text=data.text, photo=data.photo,
                            takenAt=data.takenAt, readerVersion=str((meta or {}).get("appVersion") or "phone")[:80])
        outcome = container["record_scan"](upload, request)
        if isinstance(outcome, JSONResponse):
            return outcome
        proposal = outcome.get("proposal") or {}
        payload = {"scanId": data.scanId, "receiptId": state["receiptId"], "proposal": proposal,
                   "status": outcome.get("status", "proposed")}
        answer = {"scanId": data.scanId, "mode": "receiving", "receiptId": state["receiptId"],
                  "proposal": proposal, "status": payload["status"], "replayed": bool(outcome.get("replayed"))}
        queued = board.deliver(station, "receiving", data.scanId, device, payload)
        if queued is not None:
            changes.announce("station", station, "ScanResult", device=device["deviceId"], scanId=data.scanId)
        if meta and meta.get("trial") and queued is not None:
            _log_trial("receiving", meta, data, data.text, proposal.get("verdict", ""), proposal, device)
        return answer

    def _log_trial(source: str, meta: dict, data: StationScan, text: str, verdict: str, detail: dict, device: dict) -> None:
        try:
            container["strip_trials"].log_station(
                source=source, meta=meta, text=text, verdict=verdict,
                matched_batch=str(detail.get("batchNo") or ""), matched_name=str(detail.get("medName") or ""),
                matched_exp=str(detail.get("exp") or ""), candidates=int(detail.get("candidates") or 0),
                score=float(detail.get("score") or 0.0), runner_up=float(detail.get("runnerUp") or 0.0),
                expiry_agrees=str(detail.get("expiryAgrees") or "unknown"),
                ocr_ms=int((detail.get("timings") or {}).get("ocrMs", 0) or 0),
                total_ms=int((detail.get("timings") or {}).get("totalMs", 0) or 0),
                size=len(data.photo) * 3 // 4, filename=data.scanId, device=device)
        except Exception:
            pass                       # measuring must never get in the way of scanning

    @app.post("/station/scan-mat")
    async def scan_mat(request: Request, mat_id: str = ApiQuery("", alias="matId"), layout: str = "",
                       only: str = "", wait: int = ApiQuery(0, ge=0, le=1), station: str = ""):
        own = station_of(request)
        if station and getattr(request.state, "device", None) is None and valid_station(station):
            own = station                                    # a shop PC trying a mat directly
        touch(request, own)
        state = board.state(own)
        if not state["active"] or state["mode"] != "receiving":
            return _idle() if not state["active"] else _refuse(
                409, "Mat scanning is for a receiving bill; the PC is on the Counter.", "STATION_NOT_RECEIVING")
        mat_id = mat_id or uuid.uuid4().hex[:16]
        if not valid_mat_id(mat_id):
            return _refuse(422, "matId is 4-40 letters, digits and -")
        if layout and matlib.get_layout(layout) is None:
            return _refuse(422, f"unknown mat layout {layout}")
        try:
            slots = [int(n) for n in only.split(",") if n.strip()] if only else None
        except ValueError:
            return _refuse(422, "only is a comma-separated list of slot numbers")
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > _MAT_MAX:
            return _refuse(413, "The photo is too large (40 MB at most).")
        data = await request.body()
        if not data or len(data) > _MAT_MAX:
            return _refuse(413 if data else 400, "Send the photo as a JPEG of up to 40 MB.")
        meta = None
        header = request.headers.get("x-capture-meta", "")
        if header:
            try:
                meta = json.loads(unquote(header))
            except ValueError:
                return _refuse(400, "X-Capture-Meta must be URL-encoded JSON")
        try:
            started, job = await run_in_threadpool(
                mats.start, station=own, receipt_id=state["receiptId"], mat_id=mat_id, data=data,
                layout=layout or None, only=slots, meta=meta if isinstance(meta, dict) else None,
                device=device_of(request))
        except matlib.MatNotFound as exc:
            return JSONResponse(status_code=422, content={"ok": False, "code": "MAT_MARKERS",
                                                          "message": str(exc), "found": exc.found})
        except ValueError as exc:
            return _refuse(409, str(exc))
        if wait:
            await run_in_threadpool(mats.wait, job)
            started["state"] = "done"
            return started
        return JSONResponse(status_code=202, content=started)

    @app.get("/station/mat/{mat_id}")
    def mat_view(mat_id: str, request: Request):
        view = mats.view(mat_id) if valid_mat_id(mat_id) else None
        if view is None or (not shop_pc(request) and view["station"] != station_of(request)):
            return _refuse(404, "No such mat.")
        view.pop("station", None)
        return view

    @app.get("/station/mat/{mat_id}/slots/{name}")
    def mat_slot(mat_id: str, name: str, request: Request):
        match = re.fullmatch(r"(\d{1,3})\.jpg", name)
        view = mats.view(mat_id) if valid_mat_id(mat_id) else None
        if not match or view is None or (not shop_pc(request) and view["station"] != station_of(request)):
            return _refuse(404, "No such slot.")
        path = mats.crop_path(mat_id, int(match.group(1)))
        if path is None:
            return _refuse(404, "No picture kept for this slot.")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=60"})

    # -- printing the mat ----------------------------------------------------------------
    @app.get("/station/mat-layouts")
    def layouts():
        return [layout.view() for layout in matlib.LAYOUTS.values()]

    @app.get("/station/mat-layouts/{filename}")
    def layout_file(filename: str):
        name, _, ext = filename.rpartition(".")
        layout = matlib.get_layout(name)
        if layout is None or ext not in ("pdf", "png"):
            return _refuse(404, "No such mat file. Use a4-6.pdf or a3-20.pdf.")
        return Response(matlib.mat_file(layout, ext), media_type="application/pdf" if ext == "pdf" else "image/png",
                        headers={"Content-Disposition": f'inline; filename="rxpharma-mat-{layout.name}.{ext}"'})
