"""Receiving without the camera: check a bill against the goods by eye.

The distributor's bill is the expected list. The pharmacist looks at the strips, changes any
line that differs and marks it checked. These commands are the shortcuts and the record of that:

* ``receiving.verifyAllAsBilled``  - take every unchecked line exactly as billed.
* ``receiving.amendLine``          - correct a bill line to what is true; the bill's own values, who
                                     changed them and why are kept.
* ``receiving.decideDiscrepancy``  - record what the pharmacist chose about a discrepancy
                                     (accept, amend, return, hold). The app offers; it never decides.
"""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m2 import AmendLineInput, DecideDiscrepancyInput, MarkAmendmentNoteInput, VerifyAllInput
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.event_store import NewEvent
from . import provisional
from .aggregate import fold_discrepancy, fold_invoice, fold_lot, fold_receipt
from .handlers import _DISCREPANCY, _INVOICE, _RECEIPT, line_verified
from .projectors import AmendmentRow

_LOCKED_ONCE_IN_STOCK = ("orderedQty", "freeQty", "batchNo", "exp", "mrp")


class VerifyAllAsBilledHandler:
    name = "receiving.verifyAllAsBilled"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = VerifyAllInput(**(payload or {}))
        rcpt = fold_receipt(ctx.load(_RECEIPT, data.receiptId))
        if not rcpt.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "receipt", "no such receipt")
        if rcpt.status.startswith("accepted"):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "receipt.status", "receipt already accepted")
        inv = fold_invoice(ctx.load(_INVOICE, rcpt.invoiceId))
        wanted = set(data.lineIds)
        events: list[NewEvent] = []
        done: list[str] = []
        skipped: list[dict] = []
        for line_id, line in inv.lines.items():
            if (wanted and line_id not in wanted) or line_id in rcpt.verified:
                continue
            why = self._why_not(ctx, line)
            if why is None:
                batches = [{"batchNo": line.batchNo, "exp": line.exp, "mrp": line.mrp,
                            "receivedQty": line.orderedQty + line.freeQty}]
                try:
                    events.append(line_verified(ctx, data.receiptId, line_id, batches))
                    done.append(line_id)
                    continue
                except DomainRejection as exc:
                    why = str(exc.args[0] if exc.args else exc)
            skipped.append({"lineId": line_id, "medName": line.medName, "reason": why})
        return HandlerResult(events=events, result={"verified": done, "skipped": skipped})

    @staticmethod
    def _why_not(ctx: HandlerContext, line) -> str | None:  # noqa: ANN001
        if not line.medId or ctx.query("inventory.getProduct", {"id": line.medId}) is None:
            return "not matched to a medicine yet"
        if not line.batchNo:
            return "the bill has no batch number"
        if not line.exp:
            return "the bill has no expiry date"
        if line.mrp <= 0:
            return "the bill has no MRP"
        if line.orderedQty + line.freeQty <= 0:
            return "nothing billed on this line"
        return None


class AmendLineHandler:
    name = "receiving.amendLine"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = AmendLineInput(**(payload or {}))
        inv = fold_invoice(ctx.load(_INVOICE, data.invoiceId))
        if not inv.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "invoice", "no such invoice")
        line = inv.lines.get(data.lineId)
        if line is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such invoice line")
        asked = data.model_dump(exclude={"invoiceId", "lineId", "reason"}, exclude_none=True)
        if not asked:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "amend", "nothing to change")
        if "exp" in asked:
            try:
                date.fromisoformat(asked["exp"])
            except ValueError:
                raise DomainRejection(ErrorCode.INVALID_EXPIRY, "amend.exp", "expiry must be a date (YYYY-MM-DD)") from None
        view = ctx.query("receiving.getInvoice", {"id": data.invoiceId}) or {}
        if view.get("status") == "accepted" and any(k in asked for k in _LOCKED_ONCE_IN_STOCK):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "invoice.status",
                                  "the goods are already in stock; only rate, taxable value and GST can still be corrected")
        actual = {k: v for k, v in asked.items() if getattr(line, k) != v}
        if not actual:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "amend", "the bill already says that")
        original = {k: getattr(line, k) for k in actual}
        new_rate = actual.get("rate", line.rate)
        new_qty = actual.get("orderedQty", line.orderedQty)
        ev = NewEvent(_INVOICE, data.invoiceId, "LineAmended", {
            "invoiceId": data.invoiceId, "lineId": data.lineId, "original": original, "actual": actual,
            "reason": data.reason,
            "amountChange": new_rate * new_qty - line.rate * line.orderedQty,
            "taxableChange": actual["taxable"] - line.taxable if "taxable" in actual else 0,
        })
        events = [ev]
        if inv.provisional and view.get("status") != "accepted":
            # the unchecked lot on sale follows the correction: batch, expiry, MRP and billed quantity
            after = replace(line, **actual)
            lot = fold_lot(ctx.load("batchlot", provisional.lot_id(data.lineId)))
            if lot.open:
                fix = {k: getattr(after, k) for k in ("batchNo", "exp", "mrp") if k in actual}
                if fix:
                    events.append(NewEvent("batchlot", provisional.lot_id(data.lineId), "BatchLotCorrected",
                                           {"batchId": provisional.lot_id(data.lineId), **fix}))
                units = (after.orderedQty + after.freeQty) * lot.packSize
                if ("orderedQty" in actual or "freeQty" in actual) and units != lot.received:
                    events.append(NewEvent("batchlot", provisional.lot_id(data.lineId), "LotQuantityCorrected", {
                        "batchId": provisional.lot_id(data.lineId), "delta": units - lot.received,
                        "reason": "the bill was corrected"}))
            elif not lot.exists:
                events += provisional.lot_events(
                    ctx, invoice_id=data.invoiceId, distributor=inv.distributor, invoice_no=inv.invoiceNo,
                    invoice_date=inv.date, line_id=data.lineId, med_id=after.medId, batch_no=after.batchNo, exp=after.exp,
                    mrp=after.mrp, packs=after.orderedQty + after.freeQty)
        return HandlerResult(events=events, result={"ok": True, "original": original, "actual": actual})


class DecideDiscrepancyHandler:
    name = "receiving.decideDiscrepancy"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = DecideDiscrepancyInput(**(payload or {}))
        disc = fold_discrepancy(ctx.load(_DISCREPANCY, data.discrepancyId))
        if not disc.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "discrepancy", "no such discrepancy")
        events = [NewEvent(_DISCREPANCY, data.discrepancyId, "DiscrepancyDecided", {
            "discrepancyId": data.discrepancyId, "receiptId": disc.receipt_id,
            "outcome": data.outcome, "note": data.note,
        })]
        # Accepting or amending settles it. Returning or holding leaves it open: the credit note,
        # or the supplier's answer, still has to come.
        if data.outcome in ("accept", "amend") and disc.status == "raised":
            events.append(NewEvent(_DISCREPANCY, data.discrepancyId, "DiscrepancyResolved",
                                   {"discrepancyId": data.discrepancyId, "by": "decision"}))
        return HandlerResult(events=events, result={"ok": True, "outcome": data.outcome})


class MarkAmendmentNoteHandler:
    """The credit or debit note for a correction was raised with the distributor (or is no longer needed).
    A tick the pharmacist sets; nothing else depends on it."""
    name = "receiving.markAmendmentNote"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = MarkAmendmentNoteInput(**(payload or {}))
        inv = fold_invoice(ctx.load(_INVOICE, data.invoiceId))
        if not inv.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "invoice", "no such invoice")
        ev = NewEvent(_INVOICE, data.invoiceId, "AmendmentNoteMarked", {
            "invoiceId": data.invoiceId, "amendmentEventId": data.amendmentId, "raised": data.raised})
        return HandlerResult(events=[ev], result={"ok": True, "raised": data.raised})


class GetAmendmentsQuery:
    """`receiving.getAmendments {invoiceId, lineId?}` - every correction made to a bill, oldest first,
    with the values the bill gave and what they were changed to."""
    name = "receiving.getAmendments"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(AmendmentRow).where(AmendmentRow.invoice_id == params["invoiceId"])
        if params.get("lineId"):
            stmt = stmt.where(AmendmentRow.line_id == params["lineId"])
        return [{
            "amendmentId": a.event_id, "lineId": a.line_id, "original": json.loads(a.original_json),
            "actual": json.loads(a.actual_json), "reason": a.reason, "amountChange": a.amount_change,
            "taxableChange": a.taxable_change, "by": a.actor, "at": a.at, "noteRaised": bool(a.note_raised),
        } for a in session.execute(stmt.order_by(AmendmentRow.id)).scalars()]
