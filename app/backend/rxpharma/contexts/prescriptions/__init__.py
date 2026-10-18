"""Prescriptions (Phase 8): the photo of a prescription, and the ledger of what was dispensed against it.

Photo (8.1). For H1 and other prescription-only sales the pharmacist takes a photo on the phone and it is
attached to the bill. The photo is stored as a photo only (no reading). The bill is named by sale id
(known at the counter before the bill is settled) and/or bill number; once the sale settles the
bill number is filled in, so a prescription can be found from either.

The picture itself lives on disk, written by the API; the event records that it exists, where
it came from and which bill it belongs to, so the record survives a rebuild of the read model.

Ledger (8.2, 8.3). A prescription can also be recorded as data: patient, prescriber, date, and what was
prescribed (medicine and quantity). A sale line can then be dispensed *against* it (``sale.addLine`` with
``prescriptionId``), which is how the ledger knows what has been sold so far, bill by bill, and what is
left, so a partial fill today shows the earlier fills tomorrow. Only a settled bill counts as sold.
Which fields are mandatory is still the pharmacist association's call (plan Q1): none is required except
a prescription id and at least one medicine, and recording the same id again replaces the earlier record.
Nothing is enforced at the counter - it shows what was already dispensed and leaves the decision to the
pharmacist (plan D3).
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
from ...kernel.names import party_key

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


class RxItemInput(BaseModel):
    medId: str = Field(default="", max_length=64)
    medName: str = Field(default="", max_length=120)
    qty: int = Field(ge=1, le=100000)
    unit: str = Field(default="tab", pattern="^(strip|tab|unit)$")      # strip = whole strips, tab = base units


class RecordPrescriptionInput(BaseModel):
    prescriptionId: str = Field(min_length=8, max_length=64)   # minted by the counter; the photo may share it
    patient: str = Field(default="", max_length=120)
    prescriber: str = Field(default="", max_length=120)
    issuedOn: str = Field(default="", max_length=10)            # the date written on the prescription
    note: str = Field(default="", max_length=200)
    items: list[RxItemInput] = Field(min_length=1, max_length=20)


class RecordPrescriptionHandler:
    """`prescription.record` - what a prescription says, as data. Recording the same id again replaces it."""
    name = "prescription.record"
    context = "prescriptions"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecordPrescriptionInput(**(payload or {}))
        items = []
        for item in data.items:
            product = ctx.query("inventory.getProduct", {"id": item.medId}) if item.medId else None
            if item.medId and product is None:
                raise DomainRejection(ErrorCode.NOT_FOUND, "product", f"no such medicine: {item.medId}")
            if not item.medId and not item.medName.strip():
                raise DomainRejection(ErrorCode.VALIDATION_FAILED, "prescription.item", "name the medicine prescribed")
            pack = max(int((product or {}).get("packSize") or 1), 1)
            items.append({"medId": item.medId, "medName": (product or {}).get("brand") or item.medName.strip(),
                          "qty": item.qty * pack if item.unit == "strip" else item.qty})
        ev = NewEvent(_AGG, data.prescriptionId, "PrescriptionRecorded", {
            "prescriptionId": data.prescriptionId, "patient": data.patient.strip(), "prescriber": data.prescriber.strip(),
            "issuedOn": data.issuedOn, "note": data.note, "items": items,
        })
        return HandlerResult(events=[ev], result={"prescriptionId": data.prescriptionId, "items": len(items)})


class RxRecordRow(Base):
    __tablename__ = "rx_records"

    prescription_id: Mapped[str] = mapped_column(String, primary_key=True)
    patient: Mapped[str] = mapped_column(String, default="")
    patient_key: Mapped[str] = mapped_column(String, index=True, default="")
    prescriber: Mapped[str] = mapped_column(String, default="")
    issued_on: Mapped[str] = mapped_column(String, default="")
    note: Mapped[str] = mapped_column(String, default="")
    recorded_at: Mapped[str] = mapped_column(String, default="")


class RxItemRow(Base):
    __tablename__ = "rx_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prescription_id: Mapped[str] = mapped_column(String, index=True)
    med_id: Mapped[str] = mapped_column(String, default="")
    med_name: Mapped[str] = mapped_column(String, default="")
    qty: Mapped[int] = mapped_column(Integer, default=0)                  # prescribed, in base units


class RxFillRow(Base):
    """One sale line dispensed against a prescription. ``open`` until its bill settles."""
    __tablename__ = "rx_fills"

    line_id: Mapped[str] = mapped_column(String, primary_key=True)
    prescription_id: Mapped[str] = mapped_column(String, index=True)
    sale_id: Mapped[str] = mapped_column(String, index=True)
    med_id: Mapped[str] = mapped_column(String, default="")
    qty: Mapped[int] = mapped_column(Integer, default=0)                  # base units
    status: Mapped[str] = mapped_column(String, default="open")           # open | settled | voided
    bill_no: Mapped[str] = mapped_column(String, default="")
    at: Mapped[str] = mapped_column(String, default="")


class RxLedgerProjector:
    name = "rx_ledger"
    context = "prescriptions"
    version = 1

    _EVENTS = ("PrescriptionRecorded", "LineAdded", "LineQuantitySet", "LineQuantityIncreased", "LineRemoved",
               "SaleSettled", "SaleVoided")

    def handles(self, event_type: str) -> bool:
        return event_type in self._EVENTS

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "PrescriptionRecorded":
            pid = p["prescriptionId"]
            session.execute(delete(RxItemRow).where(RxItemRow.prescription_id == pid))
            row = session.get(RxRecordRow, pid)
            if row is None:
                row = RxRecordRow(prescription_id=pid)
                session.add(row)
            row.patient, row.patient_key = p.get("patient", ""), party_key(p.get("patient", ""))
            row.prescriber, row.issued_on, row.note, row.recorded_at = p.get("prescriber", ""), p.get("issuedOn", ""), p.get("note", ""), ev.wall
            for item in p.get("items", []):
                session.add(RxItemRow(prescription_id=pid, med_id=item.get("medId", ""), med_name=item.get("medName", ""), qty=int(item["qty"])))
        elif ev.type == "LineAdded":
            if p.get("prescriptionId") and session.get(RxFillRow, p["lineId"]) is None:
                session.add(RxFillRow(line_id=p["lineId"], prescription_id=p["prescriptionId"], sale_id=p["saleId"],
                                      med_id=p["medId"], qty=int(p["qty"]), status="open", at=ev.wall))
        elif ev.type in ("LineQuantitySet", "LineQuantityIncreased", "LineRemoved"):
            fill = session.get(RxFillRow, p["lineId"])
            if fill is None or fill.status != "open":
                return
            if ev.type == "LineQuantitySet":
                fill.qty = int(p["qty"])
            elif ev.type == "LineQuantityIncreased":
                fill.qty += int(p["addQty"])
            else:
                session.delete(fill)
        elif ev.type in ("SaleSettled", "SaleVoided"):
            for fill in session.execute(select(RxFillRow).where(RxFillRow.sale_id == p["saleId"], RxFillRow.status == "open")).scalars():
                if ev.type == "SaleVoided":
                    fill.status = "voided"
                    continue
                fill.status, fill.bill_no = "settled", p.get("billNo", "") or ""
                final = next((ln for ln in p.get("lines", []) if ln.get("lineId") == fill.line_id), None)
                if final is not None:
                    fill.qty = int(final["qty"])

    def reset(self, session: Session) -> None:
        for table in (RxFillRow, RxItemRow, RxRecordRow):
            session.execute(delete(table))


class GetLedgerQuery:
    """`prescription.getLedger {prescriptionId? | patient? , medId?}` - prescriptions with, for each medicine, what was
    prescribed, what has been sold so far on settled bills (bill by bill), what is on a bill still open, and what is
    left. By patient name (spelling, case and punctuation are ignored). Shows; decides nothing."""
    name = "prescription.getLedger"

    def read(self, params: dict, session: Session) -> list[dict]:
        from ..inventory.projectors import ProductRow

        stmt = select(RxRecordRow)
        if params.get("prescriptionId"):
            stmt = stmt.where(RxRecordRow.prescription_id == params["prescriptionId"])
        if params.get("patient"):
            key = party_key(params["patient"])
            stmt = stmt.where(RxRecordRow.patient_key == key)
        records = list(session.execute(stmt.order_by(RxRecordRow.issued_on.desc(), RxRecordRow.recorded_at.desc())).scalars())
        out = []
        for rec in records:
            items = list(session.execute(select(RxItemRow).where(RxItemRow.prescription_id == rec.prescription_id).order_by(RxItemRow.id)).scalars())
            if params.get("medId") and not any(i.med_id == params["medId"] for i in items):
                continue
            fills = [f for f in session.execute(select(RxFillRow).where(
                RxFillRow.prescription_id == rec.prescription_id, RxFillRow.status != "voided").order_by(RxFillRow.at)).scalars()]
            packs = {p.product_id: max(int(p.pack_size or 1), 1) for p in session.execute(
                select(ProductRow).where(ProductRow.product_id.in_({i.med_id for i in items if i.med_id}))).scalars()} if items else {}
            view_items = []
            for item in items:
                mine = [f for f in fills if f.med_id == item.med_id] if item.med_id else []
                sold = sum(f.qty for f in mine if f.status == "settled")
                on_open = sum(f.qty for f in mine if f.status == "open")
                view_items.append({
                    "medId": item.med_id, "medName": item.med_name, "packSize": packs.get(item.med_id, 1),
                    "prescribed": item.qty, "sold": sold, "inOpenBills": on_open, "remaining": item.qty - sold,
                    "overFilled": sold > item.qty,
                    "fills": [{"billNo": f.bill_no, "saleId": f.sale_id, "at": f.at, "qty": f.qty, "status": f.status} for f in mine],
                })
            photo_ids = {rec.prescription_id} | {f.bill_no for f in fills if f.bill_no}
            has_photo = session.execute(select(PrescriptionRow.prescription_id).where(or_(
                PrescriptionRow.prescription_id == rec.prescription_id, PrescriptionRow.bill_no.in_(photo_ids)))).first() is not None
            out.append({"prescriptionId": rec.prescription_id, "patient": rec.patient, "prescriber": rec.prescriber,
                        "issuedOn": rec.issued_on, "note": rec.note, "hasPhoto": has_photo, "items": view_items})
        return out


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    command_bus.register(AttachPrescriptionHandler())
    command_bus.register(RecordPrescriptionHandler())
    query_bus.register(GetPrescriptionsQuery())
    query_bus.register(GetLedgerQuery())
    projections.register(PrescriptionProjector())
    projections.register(RxLedgerProjector())
