"""Billing projections — `bil_sales` and `bil_sale_lines` (the Counter's read
models). Own to the billing context; updated in-tx with each sale command."""
from __future__ import annotations

import json

from sqlalchemy import Boolean, Integer, String, delete
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.db import Base
from ...kernel.event_store import EventRow


class SaleRow(Base):
    __tablename__ = "bil_sales"

    sale_id: Mapped[str] = mapped_column(String, primary_key=True)
    status: Mapped[str] = mapped_column(String, default="open")
    customer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    patient_id: Mapped[str | None] = mapped_column(String, nullable=True)
    method: Mapped[str | None] = mapped_column(String, nullable=True)
    label: Mapped[str | None] = mapped_column(String, nullable=True)
    counter: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scheduled: Mapped[bool] = mapped_column(Boolean, default=False)
    started_hlc: Mapped[str] = mapped_column(String, index=True)


class SaleLineRow(Base):
    __tablename__ = "bil_sale_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    line_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    sale_id: Mapped[str] = mapped_column(String, index=True)
    med_id: Mapped[str] = mapped_column(String)
    med_name: Mapped[str] = mapped_column(String)
    batch_id: Mapped[str | None] = mapped_column(String, nullable=True)
    qty: Mapped[int] = mapped_column(Integer)
    price: Mapped[int] = mapped_column(Integer)
    mrp: Mapped[int] = mapped_column(Integer)
    pack_size: Mapped[int] = mapped_column(Integer, default=1)   # units per pack (tablets/strip)
    scheduled: Mapped[bool] = mapped_column(Boolean, default=False)


class SaleProjector:
    name = "bil_sales"
    context = "billing"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in (
            "SaleStarted", "SaleParked", "SaleResumed", "SaleSettled", "SaleVoided",
            "SaleRelabeled", "SaleCustomerSet", "ScheduledRegisterEntryOpened",
        )

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "SaleStarted":
            if session.get(SaleRow, p["saleId"]) is None:
                session.add(SaleRow(
                    sale_id=p["saleId"], status="open", customer_id=p.get("customerId"),
                    patient_id=p.get("patientId"), label=p.get("label"), counter=p.get("counter"),
                    started_hlc=ev.hlc,
                ))
            return
        row = session.get(SaleRow, p["saleId"])
        if row is None:
            return
        if ev.type == "SaleParked":
            row.status = "parked"
        elif ev.type == "SaleResumed":
            row.status = "open"
        elif ev.type == "SaleSettled":
            row.status = "settled"
            row.method = p["method"]
        elif ev.type == "SaleVoided":
            row.status = "void"
        elif ev.type == "SaleRelabeled":
            row.label = p.get("label")
        elif ev.type == "SaleCustomerSet":
            row.customer_id = p.get("customerId")
            if p.get("label") is not None:
                row.label = p.get("label")
        elif ev.type == "ScheduledRegisterEntryOpened":
            row.scheduled = True

    def reset(self, session: Session) -> None:
        session.execute(delete(SaleRow))


class SaleLineProjector:
    name = "bil_sale_lines"
    context = "billing"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in (
            "LineAdded", "BatchSelected", "LineQuantityIncreased", "LineQuantitySet", "LineRemoved",
            "SaleBatchCorrected",
        )

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "SaleBatchCorrected":
            from sqlalchemy import select
            row = session.execute(select(SaleLineRow).where(SaleLineRow.line_id == p["lineId"])).scalars().first()
            if row is not None:
                row.batch_id = p["toBatchId"]
            return
        if ev.type == "LineAdded":
            from sqlalchemy import select
            exists = session.execute(select(SaleLineRow).where(SaleLineRow.line_id == p["lineId"])).scalars().first()
            if exists is None:
                session.add(SaleLineRow(
                    line_id=p["lineId"], sale_id=p["saleId"], med_id=p["medId"], med_name=p["medName"],
                    batch_id=p.get("batchId"), qty=p["qty"], price=p["price"], mrp=p["mrp"],
                    pack_size=p.get("packSize", 1), scheduled=p.get("scheduled", False),
                ))
        elif ev.type == "BatchSelected":
            from sqlalchemy import select
            row = session.execute(select(SaleLineRow).where(SaleLineRow.line_id == p["lineId"])).scalars().first()
            if row is not None:
                row.batch_id = p["batchId"]
                if "mrp" in p:
                    row.mrp = p["mrp"]
                    row.price = p.get("price", p["mrp"])
        elif ev.type == "LineQuantityIncreased":
            from sqlalchemy import select
            row = session.execute(select(SaleLineRow).where(SaleLineRow.line_id == p["lineId"])).scalars().first()
            if row is not None:
                row.qty += p["addQty"]
        elif ev.type == "LineQuantitySet":
            from sqlalchemy import select
            row = session.execute(select(SaleLineRow).where(SaleLineRow.line_id == p["lineId"])).scalars().first()
            if row is not None:
                row.qty = p["qty"]
        elif ev.type == "LineRemoved":
            session.execute(delete(SaleLineRow).where(SaleLineRow.line_id == p["lineId"]))

    def reset(self, session: Session) -> None:
        session.execute(delete(SaleLineRow))
