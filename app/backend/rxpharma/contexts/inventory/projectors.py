"""Inventory read models (Module 02 §9). The **batchlot** is the lot identity —
including `source_invoice_id`, a **DB-enforced FK** to the purchase invoice so a
batch can never reference a non-existent invoice (the O-17 dangling class,
prevented structurally). The **holding** carries the physical truth folded from
events (ADR-014): quantity, location, condition, saleability — never an
overwritten scalar on the batch. FEFO reads batchlot⋈holding.
"""
from __future__ import annotations

import json

from sqlalchemy import Boolean, ForeignKey, Integer, String, delete
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.db import Base
from ...kernel.event_store import EventRow
from ...kernel.projection import stored
from .identity import canonical_key, pack_size


class ProductRow(Base):
    __tablename__ = "inv_products"

    product_id: Mapped[str] = mapped_column(String, primary_key=True)
    brand: Mapped[str] = mapped_column(String, index=True)
    molecule: Mapped[str] = mapped_column(String, index=True)
    strength: Mapped[str] = mapped_column(String)
    form: Mapped[str] = mapped_column(String)
    pack: Mapped[str] = mapped_column(String, default="")
    schedule: Mapped[str] = mapped_column(String, default="otc")
    pack_size: Mapped[int] = mapped_column(Integer, default=1)  # units per pack (tablets/strip)
    # One identity per medicine, tolerant of unit/spelling ("Crocin 650" ==
    # "Crocin 650mg"); catalogue dedups on this so a purchase can't fork a SKU.
    canonical_key: Mapped[str] = mapped_column(String, index=True, default="")
    hsn: Mapped[str] = mapped_column(String, default="")
    gst_rate_bps: Mapped[int] = mapped_column(Integer, default=0)
    mfr: Mapped[str] = mapped_column(String, default="")
    informal_clues: Mapped[str] = mapped_column(String, default="")


class BatchLotRow(Base):
    __tablename__ = "inv_batchlots"

    batch_id: Mapped[str] = mapped_column(String, primary_key=True)
    product_id: Mapped[str] = mapped_column(String, index=True)
    batch_no: Mapped[str] = mapped_column(String)
    mfg: Mapped[str | None] = mapped_column(String, nullable=True)
    exp: Mapped[str] = mapped_column(String, index=True)   # ISO date
    mrp: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String, default="received", index=True)
    barcode: Mapped[str | None] = mapped_column(String, nullable=True)
    # A lot put on sale from an unchecked bill line. It becomes an ordinary lot when the goods are
    # checked (confirmed), or is closed and its sales re-pointed when the batch turns out different.
    provisional: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    source_line_id: Mapped[str] = mapped_column(String, default="")
    # O-17: a batch's origin invoice must exist — enforced at the DB.
    source_invoice_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("rcv_purchase_invoices.invoice_id"), nullable=True, index=True
    )


class HoldingRow(Base):
    __tablename__ = "inv_holdings"

    batch_id: Mapped[str] = mapped_column(String, primary_key=True)  # one holding per batch (M2 base)
    location_id: Mapped[str | None] = mapped_column(String, nullable=True)
    qty: Mapped[int] = mapped_column(Integer, default=0)             # event fold (ADR-014)
    condition: Mapped[str] = mapped_column(String, default="ok")
    saleable: Mapped[bool] = mapped_column(Boolean, default=False)


class CatalogueProjector:
    name = "inv_products"
    context = "inventory"
    version = 2

    def handles(self, event_type: str) -> bool:
        return event_type in ("ProductCatalogued", "ProductMasterEnriched")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "ProductMasterEnriched":
            row = session.get(ProductRow, p["productId"])
            if row is not None:
                if p.get("hsn") and not row.hsn:
                    row.hsn = p["hsn"]
                if p.get("gstRateBps") and not row.gst_rate_bps:
                    row.gst_rate_bps = int(p["gstRateBps"])
                if p.get("mfr") and not row.mfr:
                    row.mfr = p["mfr"]
                if p.get("pack") and not row.pack:
                    row.pack = p["pack"]
                    row.pack_size = pack_size(row.form, row.pack)
            return
        if session.get(ProductRow, p["productId"]) is not None:
            return
        key = p.get("canonicalKey") or canonical_key(p["brand"], p.get("strength", ""), p.get("form", ""))
        ps = p.get("packSize") or pack_size(p.get("form", ""), p.get("pack", ""))
        session.add(ProductRow(
            product_id=p["productId"], brand=p["brand"], molecule=p.get("molecule", ""),
            strength=p.get("strength", ""), form=p.get("form", ""), pack=p.get("pack", ""),
            schedule=p.get("schedule", "otc"), canonical_key=key, pack_size=ps,
            hsn=p.get("hsn", ""), gst_rate_bps=int(p.get("gstRateBps") or 0), mfr=p.get("mfr", ""),
            informal_clues=p.get("informalClues", ""),
        ))

    def reset(self, session: Session) -> None:
        session.execute(delete(ProductRow))


class BatchLotProjector:
    """The lot identity (inv_batchlots). Quantity lives in the holding, not here."""

    name = "inv_batchlots"
    context = "inventory"
    version = 2          # v2: provisional lots (confirmed, corrected or closed when the goods are checked)

    def handles(self, event_type: str) -> bool:
        return event_type in ("BatchLotReceived", "BatchMarkedSaleable", "BatchLabelled", "BatchShortDated", "BatchExpired", "BatchRecalled", "BatchReturned", "BatchDisposed",
                              "BatchLotConfirmed", "BatchLotCorrected", "ProvisionalLotClosed")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "BatchLotReceived":
            if stored(session, BatchLotRow, p["batchId"]):
                return
            session.add(BatchLotRow(
                batch_id=p["batchId"], product_id=p["productId"], batch_no=p["batchNo"],
                mfg=p.get("mfg"), exp=p["exp"], mrp=p["mrp"], status="received",
                source_invoice_id=p.get("sourceInvoiceId"),
                provisional=bool(p.get("provisional", False)), source_line_id=p.get("sourceLineId", "") or "",
            ))
        elif ev.type in ("BatchLotConfirmed", "BatchLotCorrected"):
            row = session.get(BatchLotRow, p["batchId"])
            if row is not None:
                row.batch_no = p.get("batchNo", row.batch_no)
                row.exp = p.get("exp", row.exp)
                row.mrp = p.get("mrp", row.mrp)
                if ev.type == "BatchLotConfirmed":
                    row.provisional = False
        elif ev.type == "ProvisionalLotClosed":
            row = session.get(BatchLotRow, p["batchId"])
            if row is not None:
                row.provisional = False
                row.status = "voided"
        elif ev.type == "BatchMarkedSaleable":
            row = session.get(BatchLotRow, p["batchId"])
            if row is not None and row.status == "received":
                row.status = "saleable"
        elif ev.type == "BatchLabelled":
            row = session.get(BatchLotRow, p["batchId"])
            if row is not None:
                row.barcode = p.get("barcode")
        elif ev.type == "BatchShortDated":
            row = session.get(BatchLotRow, p["batchId"])
            if row is not None and row.status == "saleable":
                row.status = "short_dated"
        elif ev.type == "BatchExpired":
            row = session.get(BatchLotRow, p["batchId"])
            if row is not None and row.status in ("saleable", "short_dated"):
                row.status = "expired"
        elif ev.type == "BatchRecalled":
            row = session.get(BatchLotRow, p["batchId"])
            if row is not None:
                row.status = "recalled"
        elif ev.type == "BatchReturned":
            row = session.get(BatchLotRow, p["batchId"])
            if row is not None:
                row.status = "returned"
        elif ev.type == "BatchDisposed":
            row = session.get(BatchLotRow, p["batchId"])
            if row is not None:
                row.status = "disposed"

    def reset(self, session: Session) -> None:
        session.execute(delete(BatchLotRow))


class HoldingProjector:
    """The physical truth (inv_holdings): quantity fold + location + saleability.

    v2: on-hand is no longer floored at zero. When two counters sell the last strip
    at once both sales stand, so the record goes below zero and asks for a count
    (`needsCount`) instead of silently hiding the oversell."""

    name = "inv_holdings"
    context = "inventory"
    version = 3          # v3: quantity corrections and closing of provisional lots

    def handles(self, event_type: str) -> bool:
        return event_type in (
            "BatchLotReceived", "BatchMarkedSaleable", "BatchPlaced",
            "StockDecremented", "InventoryAdjusted", "BatchExpired", "BatchRecalled",
            "BatchReturned", "BatchDisposed", "LotQuantityCorrected", "ProvisionalLotClosed", "SaleStockReleased",
        )

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "BatchLotReceived":
            if not stored(session, HoldingRow, p["batchId"]):
                session.add(HoldingRow(batch_id=p["batchId"], qty=p["qty"], condition="ok", saleable=False))
            return
        row = session.get(HoldingRow, p["batchId"])
        if row is None:
            return
        if ev.type == "BatchMarkedSaleable":
            row.saleable = True
            if p.get("locationId"):
                row.location_id = p["locationId"]
        elif ev.type == "BatchPlaced":
            row.location_id = p["locationId"]
        elif ev.type == "StockDecremented":
            row.qty = row.qty - p["qty"]
        elif ev.type == "InventoryAdjusted":
            row.qty = row.qty + p["delta"]
        elif ev.type == "LotQuantityCorrected":            # the goods were counted: what arrived, not what was billed
            row.qty = row.qty + p["delta"]
        elif ev.type == "SaleStockReleased":                 # a sale was re-pointed to another batch: this one gets it back
            row.qty = row.qty + p["qty"]
        elif ev.type == "ProvisionalLotClosed":
            row.saleable = False
            row.condition = "voided"
        elif ev.type == "BatchExpired":
            row.saleable = False
            row.condition = "expired"
        elif ev.type == "BatchRecalled":
            row.saleable = False
            row.condition = "recalled"
        elif ev.type == "BatchReturned":
            row.saleable = False
            row.qty = 0
            row.condition = "returned"
        elif ev.type == "BatchDisposed":
            row.saleable = False
            row.qty = 0
            row.condition = "disposed"

    def reset(self, session: Session) -> None:
        session.execute(delete(HoldingRow))
