"""Receiving read models (Module 01 §9): the immutable purchase invoice + its
lines, the goods receipt, and discrepancies. Owned by the receiving context and
updated in-tx with each receiving command; cross-context reactions (batchlots,
search) happen post-commit off `BatchLotReceived`."""
from __future__ import annotations

import json

from sqlalchemy import Boolean, Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.db import Base
from ...kernel.event_store import EventRow
from ...kernel.projection import stored


class InvoiceRow(Base):
    __tablename__ = "rcv_purchase_invoices"

    invoice_id: Mapped[str] = mapped_column(String, primary_key=True)
    distributor: Mapped[str] = mapped_column(String, index=True)
    invoice_no: Mapped[str] = mapped_column(String, index=True)
    date: Mapped[str] = mapped_column(String)
    amount: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String, default="imported")  # imported|verified|accepted
    source: Mapped[str] = mapped_column(String, default="manual")
    vendor_gstin: Mapped[str] = mapped_column(String, default="")    # the distributor's GSTIN, when the bill gave it


class InvoiceLineRow(Base):
    __tablename__ = "rcv_invoice_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    line_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    invoice_id: Mapped[str] = mapped_column(String, index=True)
    med_id: Mapped[str] = mapped_column(String)
    med_name: Mapped[str] = mapped_column(String, default="")
    ordered_qty: Mapped[int] = mapped_column(Integer, default=0)
    free_qty: Mapped[int] = mapped_column(Integer, default=0)            # free (scheme) packs on top of ordered_qty
    batch_no: Mapped[str] = mapped_column(String, default="")
    exp: Mapped[str] = mapped_column(String, default="")
    mrp: Mapped[int] = mapped_column(Integer, default=0)
    rate: Mapped[int] = mapped_column(Integer, default=0)
    confidence: Mapped[float] = mapped_column(default=1.0)
    matched_brand: Mapped[str] = mapped_column(String, default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    received_qty: Mapped[int] = mapped_column(Integer, default=0)
    # What actually arrived against this line, JSON. A line can hold several
    # batches, so the single batch_no above is only the first of them.
    batches_json: Mapped[str] = mapped_column(String, default="")


class ReceiptRow(Base):
    __tablename__ = "rcv_goods_receipts"

    receipt_id: Mapped[str] = mapped_column(String, primary_key=True)
    invoice_id: Mapped[str] = mapped_column(String, index=True)
    status: Mapped[str] = mapped_column(String, default="opened")


class DiscrepancyRow(Base):
    __tablename__ = "rcv_discrepancies"

    discrepancy_id: Mapped[str] = mapped_column(String, primary_key=True)
    receipt_id: Mapped[str] = mapped_column(String, index=True)
    line_id: Mapped[str | None] = mapped_column(String, nullable=True)
    kind: Mapped[str] = mapped_column(String)
    qty: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String, default="raised")  # raised|cn_expected|resolved
    expected_cn: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(String, default="")


class InvoiceProjector:
    """Owns rcv_purchase_invoices + rcv_invoice_lines (the statutory record)."""

    name = "rcv_purchase_invoices"
    context = "receiving"
    version = 3          # v3: free packs on each line (rebuilt from the log on start); v2: distributor GSTIN

    def handles(self, event_type: str) -> bool:
        return event_type in ("InvoiceImported", "LineBound", "LineVerified", "GoodsAccepted", "LineAmended")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "LineAmended":
            row = session.execute(select(InvoiceLineRow).where(InvoiceLineRow.line_id == p["lineId"])).scalars().first()
            if row is None:
                return
            columns = {"orderedQty": "ordered_qty", "freeQty": "free_qty", "batchNo": "batch_no", "exp": "exp", "mrp": "mrp", "rate": "rate"}
            for key, value in p.get("actual", {}).items():
                if key in columns:
                    setattr(row, columns[key], value)
            session.flush()
            inv = session.get(InvoiceRow, row.invoice_id)
            if inv is not None:                       # the bill's value follows its lines
                inv.amount = sum(l.rate * l.ordered_qty for l in session.execute(
                    select(InvoiceLineRow).where(InvoiceLineRow.invoice_id == row.invoice_id)).scalars())
            return
        if ev.type == "InvoiceImported":
            if session.get(InvoiceRow, p["invoiceId"]) is not None:
                return
            session.add(InvoiceRow(
                invoice_id=p["invoiceId"], distributor=p["distributor"], invoice_no=p["invoiceNo"],
                date=p["date"], amount=p.get("amount", 0), status="imported", source=p.get("source", "manual"),
                vendor_gstin=(p.get("vendorGstin") or "").strip().upper(),
            ))
            for ln in p["lines"]:
                if session.get(InvoiceLineRow, ln["lineId"]) is None and \
                        session.execute(select(InvoiceLineRow).where(InvoiceLineRow.line_id == ln["lineId"])).first() is None:
                    session.add(InvoiceLineRow(
                        line_id=ln["lineId"], invoice_id=p["invoiceId"], med_id=ln["medId"],
                        med_name=ln.get("medName", ""), ordered_qty=ln["orderedQty"], batch_no=ln.get("batchNo", ""),
                        free_qty=int(ln.get("freeQty", 0) or 0),
                        exp=ln.get("exp", ""), mrp=ln.get("mrp", 0), rate=ln.get("rate", 0),
                        confidence=ln.get("confidence", 1.0), matched_brand=ln.get("matchedBrand", ""),
                    ))
        elif ev.type == "LineBound":
            row = session.execute(select(InvoiceLineRow).where(InvoiceLineRow.line_id == p["lineId"])).scalars().first()
            if row is not None:
                row.med_id = p["medId"]
                row.matched_brand = p.get("matchedBrand", "")
        elif ev.type == "LineVerified":
            row = session.execute(select(InvoiceLineRow).where(InvoiceLineRow.line_id == p["lineId"])).scalars().first()
            if row is not None:
                found = p.get("batches") or [{
                    "batchNo": p["batchNo"], "exp": p["exp"], "mrp": p["mrp"], "receivedQty": p["receivedQty"],
                }]
                row.batch_no = found[0]["batchNo"]
                row.exp = found[0]["exp"]
                row.mrp = found[0]["mrp"]
                row.received_qty = sum(b["receivedQty"] for b in found)
                row.batches_json = json.dumps(found)
                row.verified = True
            inv = session.get(InvoiceRow, row.invoice_id) if row is not None else None
            if inv is not None and inv.status == "imported":
                inv.status = "verified"
        elif ev.type == "GoodsAccepted":
            inv = session.get(InvoiceRow, p["invoiceId"])
            if inv is not None:
                inv.status = "accepted"

    def reset(self, session: Session) -> None:
        session.execute(delete(InvoiceLineRow))
        session.execute(delete(InvoiceRow))


class ReceiptProjector:
    name = "rcv_goods_receipts"
    context = "receiving"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("GoodsReceiptOpened", "LineVerified", "GoodsAccepted")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "GoodsReceiptOpened":
            if session.get(ReceiptRow, p["receiptId"]) is None:
                session.add(ReceiptRow(receipt_id=p["receiptId"], invoice_id=p["invoiceId"], status="opened"))
        elif ev.type == "LineVerified":
            row = session.get(ReceiptRow, p["receiptId"])
            if row is not None and row.status == "opened":
                row.status = "verifying"
        elif ev.type == "GoodsAccepted":
            row = session.get(ReceiptRow, p["receiptId"])
            if row is not None:
                row.status = "accepted_with_discrepancy" if p.get("withDiscrepancy") else "accepted"

    def reset(self, session: Session) -> None:
        session.execute(delete(ReceiptRow))


class OutcomeRow(Base):
    """What the pharmacist decided about a discrepancy (accept, amend, return or hold)."""
    __tablename__ = "rcv_discrepancy_outcomes"

    discrepancy_id: Mapped[str] = mapped_column(String, primary_key=True)
    outcome: Mapped[str] = mapped_column(String, default="")
    note: Mapped[str] = mapped_column(String, default="")
    actor: Mapped[str] = mapped_column(String, default="")
    at: Mapped[str] = mapped_column(String, default="")


class AmendmentRow(Base):
    """One correction to a bill line: what the bill said, what is true, who, when and why."""
    __tablename__ = "rcv_line_amendments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String, index=True)
    invoice_id: Mapped[str] = mapped_column(String, index=True)
    line_id: Mapped[str] = mapped_column(String, index=True)
    original_json: Mapped[str] = mapped_column(String, default="{}")
    actual_json: Mapped[str] = mapped_column(String, default="{}")
    reason: Mapped[str] = mapped_column(String, default="")
    amount_change: Mapped[int] = mapped_column(Integer, default=0)     # paise, listed rate x billed qty
    taxable_change: Mapped[int] = mapped_column(Integer, default=0)    # paise, net taxable value
    actor: Mapped[str] = mapped_column(String, default="")
    at: Mapped[str] = mapped_column(String, default="")
    note_raised: Mapped[bool] = mapped_column(Boolean, default=False)  # the credit/debit note for this correction was raised


def outcomes_for(session: Session, discrepancy_ids: list[str]) -> dict[str, OutcomeRow]:
    if not discrepancy_ids:
        return {}
    return {o.discrepancy_id: o for o in session.execute(
        select(OutcomeRow).where(OutcomeRow.discrepancy_id.in_(discrepancy_ids))).scalars()}


class AmendmentProjector:
    name = "rcv_line_amendments"
    context = "receiving"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("LineAmended", "AmendmentNoteMarked")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "AmendmentNoteMarked":
            row = session.execute(select(AmendmentRow).where(AmendmentRow.event_id == p["amendmentEventId"])).scalars().first()
            if row is not None:
                row.note_raised = bool(p.get("raised", True))
            return
        session.add(AmendmentRow(
            event_id=ev.event_id, invoice_id=p["invoiceId"], line_id=p["lineId"],
            original_json=json.dumps(p.get("original", {})), actual_json=json.dumps(p.get("actual", {})),
            reason=p.get("reason", ""), amount_change=int(p.get("amountChange", 0)),
            taxable_change=int(p.get("taxableChange", 0)), actor=ev.actor or "", at=ev.wall,
        ))

    def reset(self, session: Session) -> None:
        session.execute(delete(AmendmentRow))


class DiscrepancyProjector:
    name = "rcv_discrepancies"
    context = "receiving"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("DiscrepancyRaised", "CreditNoteExpected", "DiscrepancyResolved", "DiscrepancyDecided")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "DiscrepancyDecided":
            row = session.get(OutcomeRow, p["discrepancyId"])
            if row is None:
                row = OutcomeRow(discrepancy_id=p["discrepancyId"])
                session.add(row)
            row.outcome, row.note, row.actor, row.at = p["outcome"], p.get("note", ""), ev.actor or "", ev.wall
            return
        if ev.type == "DiscrepancyRaised":
            if session.get(DiscrepancyRow, p["discrepancyId"]) is None:
                session.add(DiscrepancyRow(
                    discrepancy_id=p["discrepancyId"], receipt_id=p["receiptId"], line_id=p.get("lineId"),
                    kind=p["kind"], qty=p["qty"], status="raised", note=p.get("note", ""),
                ))
        elif ev.type == "CreditNoteExpected":
            row = session.get(DiscrepancyRow, p["discrepancyId"])
            if row is not None:
                row.status = "cn_expected"
                row.expected_cn = p["amount"]
        elif ev.type == "DiscrepancyResolved":
            row = session.get(DiscrepancyRow, p["discrepancyId"])
            if row is not None:
                row.status = "resolved"

    def reset(self, session: Session) -> None:
        session.execute(delete(DiscrepancyRow))
        session.execute(delete(OutcomeRow))


class ScanRow(Base):
    """One strip read by a device for a receipt: what it read, what was proposed,
    and what a person then confirmed (or why it was set aside)."""

    __tablename__ = "rcv_scans"

    scan_id: Mapped[str] = mapped_column(String, primary_key=True)
    receipt_id: Mapped[str] = mapped_column(String, index=True)
    line_id: Mapped[str] = mapped_column(String, default="")
    device_id: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="proposed")    # proposed|confirmed|discarded
    verdict: Mapped[str] = mapped_column(String, default="")
    proposal_json: Mapped[str] = mapped_column(String, default="{}")
    confirmed_json: Mapped[str] = mapped_column(String, default="")
    hlc: Mapped[str] = mapped_column(String, index=True, default="")
    at: Mapped[str] = mapped_column(String, default="")


class ScanProjector:
    name = "rcv_scans"
    context = "receiving"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("ScanProposed", "ScanConfirmed", "ScanDiscarded")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "ScanProposed":
            if stored(session, ScanRow, p["scanId"]):
                return
            session.add(ScanRow(
                scan_id=p["scanId"], receipt_id=p["receiptId"], line_id=p.get("lineId", ""),
                device_id=ev.device or "", status="proposed", verdict=p.get("verdict", ""),
                proposal_json=json.dumps(p.get("proposal") or {}), hlc=ev.hlc, at=ev.wall,
            ))
            return
        row = session.get(ScanRow, p["scanId"])
        if row is None:
            return
        if ev.type == "ScanConfirmed":
            row.status = "confirmed"
            row.line_id = p["lineId"]
            row.confirmed_json = json.dumps({"batchNo": p["batchNo"], "exp": p["exp"], "mrp": p["mrp"], "receivedQty": 0})
        elif ev.type == "ScanDiscarded":
            row.status = "discarded"

    def reset(self, session: Session) -> None:
        session.execute(delete(ScanRow))
