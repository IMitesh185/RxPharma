"""Search (U1) — its OWN index over products + batch availability + the
brand↔salt map, built from consumed events (never reads other contexts' tables,
Database §14). Powers `search.resolve` incl. the O-6 substitution proposal.
"""
from __future__ import annotations

import json

from sqlalchemy import Boolean, Integer, String, delete
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.db import Base
from ...kernel.event_store import EventRow
from ...kernel.projection import stored


class SrchMed(Base):
    __tablename__ = "srch_med"

    product_id: Mapped[str] = mapped_column(String, primary_key=True)
    brand: Mapped[str] = mapped_column(String, index=True)
    molecule: Mapped[str] = mapped_column(String, index=True)
    strength: Mapped[str] = mapped_column(String)
    form: Mapped[str] = mapped_column(String)
    schedule: Mapped[str] = mapped_column(String, default="otc")
    pack_size: Mapped[int] = mapped_column(Integer, default=1)


class SrchBatch(Base):
    __tablename__ = "srch_batch"

    batch_id: Mapped[str] = mapped_column(String, primary_key=True)
    product_id: Mapped[str] = mapped_column(String, index=True)
    batch_no: Mapped[str] = mapped_column(String)
    exp: Mapped[str] = mapped_column(String, index=True)
    mrp: Mapped[int] = mapped_column(Integer)
    qty: Mapped[int] = mapped_column(Integer, default=0)
    saleable: Mapped[bool] = mapped_column(Boolean, default=False)
    location_id: Mapped[str | None] = mapped_column(String, nullable=True)  # shelf / rack spot
    # U2 provenance origin (denormalised from BatchLotReceived; no foreign reads).
    source_invoice_id: Mapped[str | None] = mapped_column(String, nullable=True)
    distributor: Mapped[str | None] = mapped_column(String, nullable=True)
    invoice_no: Mapped[str | None] = mapped_column(String, nullable=True)
    invoice_date: Mapped[str | None] = mapped_column(String, nullable=True)


class SrchBatchBuyer(Base):
    """Who a lot was sold to (U2). One row per settled sale line touching a batch."""

    __tablename__ = "srch_batch_buyer"

    line_id: Mapped[str] = mapped_column(String, primary_key=True)
    batch_id: Mapped[str] = mapped_column(String, index=True)
    sale_id: Mapped[str] = mapped_column(String, index=True)
    customer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    qty: Mapped[int] = mapped_column(Integer, default=0)
    hlc: Mapped[str] = mapped_column(String)


class SearchProjector:
    name = "srch"
    context = "search"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in (
            "ProductCatalogued", "BatchLotReceived", "BatchMarkedSaleable",
            "StockDecremented", "SaleSettled", "SaleBatchCorrected",
        )

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "SaleBatchCorrected":              # the buyer is now of the batch actually handed over
            buyer = session.get(SrchBatchBuyer, p["lineId"])
            if buyer is not None:
                buyer.batch_id = p["toBatchId"]
            return
        if ev.type == "ProductCatalogued":
            if session.get(SrchMed, p["productId"]) is None:
                session.add(SrchMed(
                    product_id=p["productId"], brand=p["brand"], molecule=p["molecule"],
                    strength=p["strength"], form=p["form"], schedule=p.get("schedule", "otc"),
                    pack_size=p.get("packSize", 1),
                ))
        elif ev.type == "BatchLotReceived":
            if not stored(session, SrchBatch, p["batchId"]):
                session.add(SrchBatch(
                    batch_id=p["batchId"], product_id=p["productId"], batch_no=p["batchNo"],
                    exp=p["exp"], mrp=p["mrp"], qty=p["qty"], saleable=False,
                    source_invoice_id=p.get("sourceInvoiceId"), distributor=p.get("distributor"),
                    invoice_no=p.get("invoiceNo"), invoice_date=p.get("invoiceDate"),
                ))
        elif ev.type == "BatchMarkedSaleable":
            row = session.get(SrchBatch, p["batchId"])
            if row is not None:
                row.saleable = True
                if p.get("locationId"):
                    row.location_id = p["locationId"]
        elif ev.type == "StockDecremented":
            row = session.get(SrchBatch, p["batchId"])
            if row is not None:
                row.qty = max(0, row.qty - p["qty"])
        elif ev.type == "SaleSettled":
            for ln in p.get("lines", []):
                if ln.get("batchId") and session.get(SrchBatchBuyer, ln["lineId"]) is None:
                    session.add(SrchBatchBuyer(
                        line_id=ln["lineId"], batch_id=ln["batchId"], sale_id=p["saleId"],
                        customer_id=p.get("customerId"), qty=ln["qty"], hlc=ev.hlc,
                    ))

    def reset(self, session: Session) -> None:
        session.execute(delete(SrchBatchBuyer))
        session.execute(delete(SrchBatch))
        session.execute(delete(SrchMed))
