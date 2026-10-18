"""Prescription photos: a phone (or this PC) uploads the photo, the shop PC views it.

A phone may only upload; looking at a prescription is for the shop PC, because it is health
information. The photo is stored as a file named by its id (checked, so no path can be chosen by
the caller); the command records that it exists and which bill it belongs to.
"""
from __future__ import annotations

import base64
import binascii
import os
import re

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from ..contracts.envelopes import Command, Rejection
from ..contracts.errors import DomainRejection, InfraError
from ..kernel import access

_PHOTO_MAX = 4 * 1024 * 1024        # a prescription photo must stay legible, so more than a strip photo
_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class PrescriptionUpload(BaseModel):
    prescriptionId: str = Field(min_length=8, max_length=64)
    saleId: str = Field(default="", max_length=64)
    billNo: str = Field(default="", max_length=40)
    takenAt: str = Field(default="", max_length=40)
    note: str = Field(default="", max_length=200)
    photo: str = Field(max_length=(_PHOTO_MAX * 4) // 3 + 8)        # base64 JPEG


def _rejection(status: int, code: str, rule: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content=Rejection(code=code, rule=rule, message=message).model_dump())


def mount(app: FastAPI, container: dict) -> None:
    folder = container["rx_dir"]

    def path_of(prescription_id: str) -> str:
        return os.path.join(folder, f"{prescription_id}.jpg")

    def shop_pc(request: Request) -> bool:
        device = getattr(request.state, "device", None)
        if device is not None:
            return device["scope"] == "station"
        return access.is_local(access.client_host(request))

    @app.post("/prescriptions")
    def upload(data: PrescriptionUpload, request: Request):
        if not _ID.match(data.prescriptionId):
            return _rejection(422, "VALIDATION_FAILED", "prescription.id", "the prescription id must be a plain id")
        try:
            photo = base64.b64decode(data.photo, validate=True)
        except (binascii.Error, ValueError):
            return _rejection(400, "VALIDATION_FAILED", "prescription.photo", "the photo is not valid base64")
        if len(photo) > _PHOTO_MAX or not photo.startswith(b"\xff\xd8"):
            return _rejection(400, "VALIDATION_FAILED", "prescription.photo", "send the photo as a JPEG of up to 4 MB")
        device = getattr(request.state, "device", None)
        command = Command(
            name="prescription.attach", correlation=f"rx-{data.prescriptionId}",
            payload={"prescriptionId": data.prescriptionId, "saleId": data.saleId, "billNo": data.billNo,
                     "takenAt": data.takenAt, "size": len(photo), "note": data.note},
            actor=(device["owner"] or device["name"]) if device else None,
            device=device["deviceId"] if device else None,
        )
        try:
            done = container["command_bus"].dispatch(command)
        except DomainRejection as dr:
            return _rejection(422, dr.code.value, dr.rule, dr.message)
        except InfraError as ie:
            return _rejection(503, ie.code.value, ie.code.value, ie.message)
        if not os.path.exists(path_of(data.prescriptionId)):            # a resend keeps the first photo
            os.makedirs(folder, exist_ok=True)
            with open(path_of(data.prescriptionId), "wb") as f:
                f.write(photo)
        return {**done.result, "replayed": done.replayed}

    @app.get("/prescriptions/{prescription_id}/photo")
    def photo(prescription_id: str, request: Request):
        if not shop_pc(request):
            return _rejection(403, "FORBIDDEN", "prescription.view", "Only a shop PC can open a prescription.")
        if not _ID.match(prescription_id) or not os.path.exists(path_of(prescription_id)):
            return JSONResponse(status_code=404, content={"ok": False, "message": "No such prescription photo."})
        return FileResponse(path_of(prescription_id), media_type="image/jpeg",
                            headers={"Cache-Control": "private, no-store"})
