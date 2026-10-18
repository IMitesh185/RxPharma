"""Prescriptions (Phase 8): a photo of the prescription, kept with the bill it was filled against.

For H1 and other prescription-only sales the pharmacist takes a photo on the phone and it is
attached to the bill. The photo is stored as a photo only (no reading, no structured fields
yet - which fields are mandatory is still to be decided, plan Q1). The bill is named by sale id
(known at the counter before the bill is settled) and/or bill number; once the sale settles the
bill number is filled in, so a prescription can be found from either.

The picture itself lives on disk, written by the API; the event records that it exists, where
it came from and which bill it belongs to, so the record survives a rebuild of the read model.
"""
from __future__ import annotations

import json

from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, delete, or_, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_AGG = "prescription"


class AttachPrescriptionInput(BaseModel):
    prescriptionId: str = Field(min_length=8, max_length=64)   # minted by the device, so a retry is the same photo
    saleId: str = Field(default="", max_length=64)
    billNo: str = Field(default="", max_length=40)
    takenAt: str = Field(default="", max_length=40)             # the device's clock, for information only
    size: int = Field(default=0, ge=0)
    note: str = Field(default="", max_length=200)


class PrescriptionRow(Base):
    __tablename__ = "rx_prescriptions"

    prescription_id: Mapped[str] = mapped_column(String, primary_key=True)
    sale_id: Mapped[str] = mapped_column(String, index=True, default="")
    bill_no: Mapped[str] = mapped_column(String, index=True, default="")
    taken_at: Mapped[str] = mapped_column(String, default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(String, default="")
    device: Mapped[str] = mapped_column(String, default="")
    attached_at: Mapped[str] = mapped_column(String, default="")


class AttachPrescriptionHandler:
    name = "prescription.attach"
    context = "prescriptions"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = AttachPrescriptionInput(**(payload or {}))
        if not (data.saleId or data.billNo):
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "prescription.bill",
                                  "say which bill the prescription belongs to (sale id or bill number)")
        bill_no = data.billNo
        if data.saleId and not bill_no:
            # a sale already settled has its bill number on record; an open one gets it when it settles
            for ev in ctx.load("sale", data.saleId):
                if ev.type == "SaleSettled":
                    bill_no = json.loads(ev.payload).get("billNo", "") or ""
        ev = NewEvent(_AGG, data.prescriptionId, "PrescriptionAttached", {
            "prescriptionId": data.prescriptionId, "saleId": data.saleId, "billNo": bill_no,
            "takenAt": data.takenAt, "size": data.size, "note": data.note,
        })
        return HandlerResult(events=[ev], result={"prescriptionId": data.prescriptionId, "billNo": bill_no})


class PrescriptionProjector:
    name = "rx_prescriptions"
    context = "prescriptions"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("PrescriptionAttached", "SaleSettled")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "PrescriptionAttached":
            if session.get(PrescriptionRow, p["prescriptionId"]) is None:
                session.add(PrescriptionRow(
                    prescription_id=p["prescriptionId"], sale_id=p.get("saleId", ""), bill_no=p.get("billNo", ""),
                    taken_at=p.get("takenAt", ""), size=p.get("size", 0), note=p.get("note", ""),
                    device=ev.device or "", attached_at=ev.wall))
        else:                                              # the sale settled: its prescriptions now know the bill number
            for row in session.execute(select(PrescriptionRow).where(
                    PrescriptionRow.sale_id == p["saleId"], PrescriptionRow.bill_no == "")).scalars():
                row.bill_no = p.get("billNo", "") or ""

    def reset(self, session: Session) -> None:
        session.execute(delete(PrescriptionRow))


def _view(row: PrescriptionRow) -> dict:
    return {"prescriptionId": row.prescription_id, "saleId": row.sale_id, "billNo": row.bill_no,
            "takenAt": row.taken_at, "size": row.size, "note": row.note, "device": row.device,
            "attachedAt": row.attached_at}


class GetPrescriptionsQuery:
    """`prescription.get {billNo? | saleId? | prescriptionId?}` - the photos kept for a bill, oldest first."""
    name = "prescription.get"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(PrescriptionRow)
        keys = []
        if params.get("billNo"):
            keys.append(PrescriptionRow.bill_no == params["billNo"])
        if params.get("saleId"):
            keys.append(PrescriptionRow.sale_id == params["saleId"])
        if params.get("prescriptionId"):
            keys.append(PrescriptionRow.prescription_id == params["prescriptionId"])
        if not keys:
            return []
        return [_view(r) for r in session.execute(
            stmt.where(or_(*keys)).order_by(PrescriptionRow.attached_at, PrescriptionRow.prescription_id)).scalars()]


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    command_bus.register(AttachPrescriptionHandler())
    query_bus.register(GetPrescriptionsQuery())
    projections.register(PrescriptionProjector())
