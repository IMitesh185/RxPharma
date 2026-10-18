from __future__ import annotations

import json
from datetime import date

from sqlalchemy import Integer, String, Text, delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Mapped, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...kernel.db import Base


class BillNumberRow(Base):
    __tablename__ = "bil_number_sequence"
    period: Mapped[str] = mapped_column(String, primary_key=True)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False)


class SavedBillRow(Base):
    __tablename__ = "bil_saved_bills"
    sale_id: Mapped[str] = mapped_column(String, primary_key=True)
    bill_no: Mapped[str] = mapped_column(String, unique=True, index=True)
    issued_at: Mapped[str] = mapped_column(String, index=True)
    customer_name: Mapped[str] = mapped_column(String, index=True)
    total: Mapped[int] = mapped_column(Integer)
    event_id: Mapped[str] = mapped_column(String)
    document_json: Mapped[str] = mapped_column(Text)


def issue_document(context, state, pricing, customer=None):
    issued_at = context.clock.wall_iso()
    day = date.fromisoformat(issued_at[:10])
    start_year = day.year if day.month >= 4 else day.year - 1
    period = f"{start_year % 100:02d}-{(start_year + 1) % 100:02d}"
    statement = insert(BillNumberRow).values(period=period, last_number=1)
    statement = statement.on_conflict_do_update(index_elements=[BillNumberRow.period],
        set_={"last_number": BillNumberRow.last_number + 1}).returning(BillNumberRow.last_number)
    number = context.session.execute(statement).scalar_one()
    bill_no = f"RX{period}-{number:06d}"
    customer = customer or {}
    profile = context.query("customer.get", {"id": state.customerId}) if state.customerId else {}
    profile = profile or {}
    prescriber = ""
    for event in context.load("sale", state.saleId):
        if event.type == "ScheduledRegisterEntryOpened":
            prescriber = json.loads(event.payload).get("prescriber", "")
    lines = []
    for line, amounts in zip(state.lines, pricing["lines"]):
        batch = context.query("inventory.getBatch", {"id": line.batchId}) if line.batchId else {}
        product = context.query("inventory.getProduct", {"id": line.medId}) or {}
        batch = batch or {}
        quantity = line.qty // max(line.packSize, 1) if line.saleUnit == "strip" else line.qty
        lines.append({
            "lineId": line.lineId, "productId": line.medId, "batchId": line.batchId,
            "name": line.medName, "manufacturer": product.get("manufacturer", ""),
            "batch": batch.get("batchNo", ""), "expiry": batch.get("exp", ""),
            "qty": quantity, "baseQty": line.qty, "unit": line.saleUnit,
            "packSize": line.packSize, "pack": f"{line.packSize} tabs" if line.packSize > 1 else product.get("form", "unit"),
            "mrp": line.mrp, "gross": amounts["gross"], "discount": amounts["discount"], "amount": amounts["total"],
        })
    return {
        "version": 1, "saleId": state.saleId, "billNo": bill_no, "issuedAt": issued_at,
        "customerName": customer.get("customerName") or profile.get("name") or state.label or "",
        "customerAddress": customer.get("customerAddress") or profile.get("address") or "",
        "doctor": customer.get("prescriber") or prescriber,
        "pharmacy": context.query("printing.getSettings")["pharmacy"], "lines": lines, "payment": state.method or "paid",
        "gross": pricing["gross"], "discount": pricing["discountTotal"],
        "adjustment": pricing["adjustment"], "roundOff": pricing["roundOff"], "total": pricing["total"],
    }


class SavedBillProjector:
    name = "bil_saved_bills"
    context = "billing"
    version = 1

    def handles(self, event_type):
        return event_type == "SaleSettled"

    def apply(self, session, event):
        payload = json.loads(event.payload)
        document = payload.get("document")
        if not document:
            return
        existing = session.get(SavedBillRow, document["saleId"])
        if existing:
            if existing.event_id != event.event_id:
                raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "sale", "This bill is already saved.")
            return
        session.add(SavedBillRow(sale_id=document["saleId"], bill_no=document["billNo"],
            issued_at=document["issuedAt"], customer_name=document["customerName"], total=document["total"],
            event_id=event.event_id, document_json=json.dumps(document, ensure_ascii=False)))

    def reset(self, session):
        session.execute(delete(SavedBillRow))


class GetSavedBillQuery:
    name = "printing.getBill"

    def read(self, params, session):
        row = session.get(SavedBillRow, params.get("saleId", ""))
        if row is None and params.get("billNo"):
            row = session.scalar(select(SavedBillRow).where(SavedBillRow.bill_no == params["billNo"]))
        return json.loads(row.document_json) if row else None


class ListSavedBillsQuery:
    name = "printing.listBills"

    def read(self, params, session):
        statement = select(SavedBillRow)
        search = str(params.get("search", "")).strip()
        if search:
            statement = statement.where(SavedBillRow.bill_no.contains(search, autoescape=True)
                | SavedBillRow.customer_name.contains(search, autoescape=True))
        if params.get("from"):
            statement = statement.where(SavedBillRow.issued_at >= params["from"])
        if params.get("to"):
            statement = statement.where(SavedBillRow.issued_at < str(params["to"]) + "T99")
        rows = session.scalars(statement.order_by(SavedBillRow.issued_at.desc(), SavedBillRow.bill_no.desc())
            .limit(min(max(int(params.get("limit", 100)), 1), 500))).all()
        return [{"saleId": row.sale_id, "billNo": row.bill_no, "issuedAt": row.issued_at,
                 "customerName": row.customer_name, "total": row.total} for row in rows]