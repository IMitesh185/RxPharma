"""Receiving from phones: a scan (what the phone read, with an optional crop) and
who is working on which bill.

A scan is recorded through the command bus like everything else - attributed to the
device, idempotent by the device's own scan id, refused once the bill is added to
stock. The crop is kept on disk only when the scan needs a person's attention, as
the evidence they look at (and the distributor, if it comes to that).

A phone that cannot read (an old phone whose reader will not run) sends the photo
instead, and this PC's background reader reads it - if this PC can read at all.
"""
from __future__ import annotations

import base64
import binascii
import os
import re
import threading

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from ..contexts.mailbox.reading import ReaderBusy, ReaderUnavailable
from ..contracts.envelopes import Command, Rejection
from ..contracts.errors import DomainRejection, InfraError
from ..contracts.m2 import RecordScanInput

_CROP_MAX = 300 * 1024
_PHOTO_MAX = 1536 * 1024          # a phone photo at reading size (about 2000 px), as JPEG
_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
_THIS_PC = {"deviceId": "this-pc", "name": "This PC", "owner": "", "scope": "station"}


class ScanUpload(RecordScanInput):
    crop: str = Field(default="", max_length=(_CROP_MAX * 4) // 3 + 8)    # base64 JPEG of the text block
    photo: str = Field(default="", max_length=(_PHOTO_MAX * 4) // 3 + 8)  # base64 JPEG, from a phone that cannot read


class PresenceInput(BaseModel):
    receiptId: str = Field(min_length=8, max_length=64)
    lineId: str = Field(default="", max_length=64)
    queued: int = Field(default=0, ge=0, le=100000)      # scans taken but not yet sent
    leaving: bool = False


def _rejection(status: int, code: str, rule: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content=Rejection(code=code, rule=rule, message=message).model_dump())


def _jpeg(b64: str, limit: int) -> bytes | None:
    """The JPEG in a base64 field, or None when it is not one or is too big."""
    try:
        data = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        return None
    return data if len(data) <= limit and data.startswith(b"\xff\xd8") else None


def mount(app: FastAPI, container: dict) -> None:
    scans_dir = container["scans_dir"]
    reading_now: set[str] = set()
    reading_lock = threading.Lock()

    def who(request: Request) -> dict:
        return getattr(request.state, "device", None) or _THIS_PC

    def crop_path(receipt_id: str, scan_id: str) -> str:
        return os.path.join(scans_dir, receipt_id, f"{scan_id}.jpg")

    def recorded(scan_id: str) -> str | None:
        """What became of a scan already recorded (proposed / confirmed / discarded)."""
        from ..contexts.receiving.projectors import ScanRow
        with container["db"].session() as s:
            row = s.get(ScanRow, scan_id)
            return row.status if row is not None else None

    def read_on_this_pc(photo: bytes) -> str:
        """For a phone that cannot read: the background reader reads its photo at
        receiving priority (counter scans go first; it pauses while counters are busy)."""
        from ..contexts.mailbox.reading import RECEIVING
        from ..contexts.receiving.strip import read_strip

        def usable(text: str) -> bool:       # the way up that gives a batch and an expiry
            found = read_strip(text)
            return bool(found.batch and found.exp)

        run = container["reader"].read_image(photo, priority=RECEIVING, accept=usable, max_side=2000, limit=4)
        return run.read.text

    @app.post("/receiving/scans")
    def record_scan(data: ScanUpload, request: Request):
        if not _ID.match(data.scanId) or not _ID.match(data.receiptId):
            return _rejection(422, "VALIDATION_FAILED", "scan.ids", "scan and receipt ids must be plain ids")
        crop = b""
        if data.crop:
            try:
                crop = base64.b64decode(data.crop, validate=True)
            except (binascii.Error, ValueError):
                return _rejection(400, "VALIDATION_FAILED", "scan.crop", "the crop is not valid base64")
            if len(crop) > _CROP_MAX or not crop.startswith(b"\xff\xd8"):
                return _rejection(400, "VALIDATION_FAILED", "scan.crop", "send the crop as a JPEG of up to 300 KB")
        if data.photo and not data.manual and not data.text.strip() and recorded(data.scanId) is None:
            photo = _jpeg(data.photo, _PHOTO_MAX)
            if photo is None:
                return _rejection(400, "VALIDATION_FAILED", "scan.photo", "send the photo as a JPEG of up to 1.5 MB")
            with reading_lock:
                if data.scanId in reading_now:          # a resend while the first is still being read
                    return _rejection(503, "READER_BUSY", "scan.photo", "still reading this photo - try again shortly")
                reading_now.add(data.scanId)
            try:
                text = read_on_this_pc(photo)
            except ReaderUnavailable as exc:
                return _rejection(422, "READER_UNAVAILABLE", "scan.photo",
                                  f"No PC in this shop can read photos ({exc}). Pick or type the batch on the phone.")
            except ReaderBusy as exc:
                return _rejection(503, "READER_BUSY", "scan.photo", str(exc))
            finally:
                with reading_lock:
                    reading_now.discard(data.scanId)
            data = data.model_copy(update={"text": text, "readerVersion": f"pc:{data.readerVersion}"[:80]})
            crop = crop or photo                     # the evidence a person looks at if it needs checking
        device = getattr(request.state, "device", None)
        command = Command(
            name="receiving.recordScan", payload=data.model_dump(exclude={"crop", "photo"}),
            correlation=f"scan-{data.scanId}",
            actor=(device["owner"] or device["name"]) if device else None,
            device=device["deviceId"] if device else None,
        )
        try:
            done = container["command_bus"].dispatch(command)
        except DomainRejection as dr:
            return _rejection(422, dr.code.value, dr.rule, dr.message)
        except InfraError as ie:
            return _rejection(503, ie.code.value, ie.code.value, ie.message)
        result = dict(done.result)
        verdict = (result.get("proposal") or {}).get("verdict")
        if crop and verdict and verdict != "match":
            os.makedirs(os.path.dirname(crop_path(data.receiptId, data.scanId)), exist_ok=True)
            with open(crop_path(data.receiptId, data.scanId), "wb") as f:
                f.write(crop)
        result["replayed"] = done.replayed
        result["status"] = recorded(data.scanId) or "proposed"     # settled since, if this was a resend
        return result

    container["record_scan"] = record_scan          # the station channel records a receiving scan the same way

    @app.get("/receiving/scans/{scan_id}/crop")
    def scan_crop(scan_id: str, receiptId: str):  # noqa: N803 - the API's casing
        if not _ID.match(scan_id) or not _ID.match(receiptId):
            return JSONResponse(status_code=404, content={"ok": False})
        path = crop_path(receiptId, scan_id)
        if not os.path.exists(path):
            return JSONResponse(status_code=404, content={"ok": False, "message": "No picture kept for this scan."})
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    @app.post("/receiving/presence")
    def presence(data: PresenceInput, request: Request):
        device = who(request)
        board = container["presence"]
        changed = (board.leave(data.receiptId, device["deviceId"]) if data.leaving
                   else board.report(data.receiptId, device, data.lineId, data.queued))
        if changed:
            container["changes"].announce("receipt", data.receiptId, "PresenceChanged",
                                          device=device["deviceId"], receiptId=data.receiptId)
        return {"ok": True, "on": board.on(data.receiptId)}
