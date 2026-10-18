"""Scans on a receiving bill: record what a device read, confirm or set it aside.

Recording a scan only proposes (ADR-016/017): nothing reaches stock until a person
confirms the scan for a line and the line is checked. Every scan is stamped with
the bill it was taken for, so switching bills or tabs can never move it.
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m2 import ConfirmLineInput, ConfirmScanInput, DiscardScanInput, RecordScanInput, SetCountInput
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.event_store import EventStore, NewEvent
from .aggregate import fold_invoice, fold_receipt
from .projectors import DiscrepancyRow, InvoiceLineRow, InvoiceRow, ReceiptRow
from .scans import BillLine, Proposal, iso_expiry, propose
from .strip import _key

_RECEIPT = "receipt"
_INVOICE = "invoice"
_TEXT_KEPT = 4000          # of the read text, for checking a disputed scan later


def _open_receipt(ctx: HandlerContext, receipt_id: str):  # noqa: ANN202
    rcpt = fold_receipt(ctx.load(_RECEIPT, receipt_id))
    if not rcpt.exists:
        raise DomainRejection(ErrorCode.NOT_FOUND, "receipt", "no such receipt")
    if rcpt.status.startswith("accepted"):
        raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "receipt.status",
                              "this bill was already added to stock - the scan was not used")
    return rcpt


def _bill_lines(inv, rcpt) -> list[BillLine]:  # noqa: ANN001
    return [
        BillLine(line_id=l.lineId, med_id=l.medId, med_name=l.medName, batch_no=l.batchNo, exp=l.exp,
                 mrp=l.mrp, ordered_qty=l.orderedQty, confirmed=list(rcpt.scanned.get(l.lineId, [])))
        for l in inv.lines.values()
    ]


class RecordScanHandler:
    name = "receiving.recordScan"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecordScanInput(**(payload or {}))
        rcpt = _open_receipt(ctx, data.receiptId)
        if data.scanId in rcpt.scans:     # the same scan sent again after a dropped connection
            seen = rcpt.scans[data.scanId]
            # answer as the first time (the device may never have seen that answer), with
            # what has become of it since
            return HandlerResult(events=[], result={"scanId": data.scanId, "duplicate": True,
                                                    "proposal": seen.get("proposal") or None,
                                                    "status": seen.get("status", "proposed")})
        inv = fold_invoice(ctx.load(_INVOICE, rcpt.invoiceId))
        lines = _bill_lines(inv, rcpt)

        if data.manual:
            if data.lineHint not in inv.lines:
                raise DomainRejection(ErrorCode.NOT_FOUND, "line", "pick the bill line this strip belongs to")
            line = inv.lines[data.lineHint]
            proposal = Proposal(verdict="manual", reason="picked from the bill or typed", line_id=line.lineId,
                                med_id=line.medId, med_name=line.medName, batch_no=data.batchNo.strip(),
                                exp=data.exp.strip(), mrp=data.mrp)
        else:
            text_lines = [t.strip() for t in data.text.splitlines() if t.strip()]
            identified = ctx.query("inventory.identifyFromText", {"lines": text_lines, "threshold": 0.75}) if text_lines else {}
            proposal = propose(data.text, lines, identified or {}, ctx.clock.wall_iso()[:10])
            if proposal.verdict == "not_on_bill":
                proposal.elsewhere = ctx.query("receiving.findElsewhere", {
                    "medId": proposal.med_id, "batchNo": proposal.batch_no, "excludeReceiptId": data.receiptId,
                })
            if proposal.verdict == "ambiguous" and data.lineHint in proposal.choices:
                proposal.line_id = data.lineHint      # the line the person had open breaks the tie, still unconfirmed

        found = proposal.as_dict()
        ev = NewEvent(_RECEIPT, data.receiptId, "ScanProposed", {
            "scanId": data.scanId, "receiptId": data.receiptId, "lineId": proposal.line_id,
            "verdict": proposal.verdict, "proposal": found,
            "readerVersion": data.readerVersion, "takenAt": data.takenAt,
            "text": data.text[:_TEXT_KEPT],
        })
        return HandlerResult(events=[ev], result={"scanId": data.scanId, "proposal": found})


class ConfirmScanHandler:
    name = "receiving.confirmScan"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ConfirmScanInput(**(payload or {}))
        rcpt = _open_receipt(ctx, data.receiptId)
        scan = rcpt.scans.get(data.scanId)
        if scan is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "scan", "no such scan on this bill")
        if scan["status"] != "proposed":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "scan.status", f"this scan was already {scan['status']}")
        inv = fold_invoice(ctx.load(_INVOICE, rcpt.invoiceId))
        line = inv.lines.get(data.lineId)
        if line is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such line on this bill")
        if not _key(data.batchNo):
            raise DomainRejection(ErrorCode.INVALID_BATCH, "batchNo", "batch number required")
        exp = iso_expiry(data.exp)
        today = ctx.clock.wall_iso()[:10]
        if not exp:
            raise DomainRejection(ErrorCode.INVALID_EXPIRY, "exp", "the expiry could not be understood - type it as MM/YY")
        if exp < today:
            raise DomainRejection(ErrorCode.INVALID_EXPIRY, "INV-4",
                                  "this strip has expired - raise a discrepancy instead of adding it")
        ev = NewEvent(_RECEIPT, data.receiptId, "ScanConfirmed", {
            "scanId": data.scanId, "receiptId": data.receiptId, "lineId": data.lineId,
            "batchNo": data.batchNo.strip(), "exp": exp, "mrp": data.mrp or line.mrp,
        })
        return HandlerResult(events=[ev], result={"ok": True, "lineId": data.lineId, "exp": exp})


class DiscardScanHandler:
    name = "receiving.discardScan"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = DiscardScanInput(**(payload or {}))
        rcpt = _open_receipt(ctx, data.receiptId)
        scan = rcpt.scans.get(data.scanId)
        if scan is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "scan", "no such scan on this bill")
        if scan["status"] != "proposed":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "scan.status", f"this scan was already {scan['status']}")
        ev = NewEvent(_RECEIPT, data.receiptId, "ScanDiscarded", {
            "scanId": data.scanId, "receiptId": data.receiptId, "reason": data.reason.strip(),
        })
        return HandlerResult(events=[ev], result={"ok": True})


def _known_batches(line, rcpt) -> list[dict]:  # noqa: ANN001
    """The batches a line can hold: what people confirmed from scans (the label is
    the truth) and the billed batch, each once."""
    out: dict[str, dict] = {}
    for b in rcpt.scanned.get(line.lineId, []):
        out.setdefault(_key(b["batchNo"]), b)
    if _key(line.batchNo):
        out.setdefault(_key(line.batchNo), {"batchNo": line.batchNo, "exp": line.exp, "mrp": line.mrp})
    return list(out.values())


class SetCountHandler:
    name = "receiving.setCount"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SetCountInput(**(payload or {}))
        rcpt = _open_receipt(ctx, data.receiptId)
        inv = fold_invoice(ctx.load(_INVOICE, rcpt.invoiceId))
        line = inv.lines.get(data.lineId)
        if line is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such line on this bill")
        known = {_key(b["batchNo"]) for b in _known_batches(line, rcpt)}
        if _key(data.batchNo) not in known:
            raise DomainRejection(ErrorCode.INVALID_BATCH, "receiving.count",
                                  "scan a strip of this batch before counting it")
        ev = NewEvent(_RECEIPT, data.receiptId, "CountRecorded", {
            "receiptId": data.receiptId, "lineId": data.lineId, "batchNo": data.batchNo.strip(), "qty": data.qty,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class ConfirmLineHandler:
    """Check a line from the devices' work: every scanned batch with the counts all
    devices made, added up, through the same rules as the check screen."""

    name = "receiving.confirmLine"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        from .handlers import line_verified

        data = ConfirmLineInput(**(payload or {}))
        rcpt = _open_receipt(ctx, data.receiptId)
        current = rcpt.line_versions.get(data.lineId, 0)
        if data.baseVersion is not None and data.baseVersion != current:
            raise DomainRejection(ErrorCode.STALE_VERSION, "receiving.lineVersion",
                                  "this line was changed on another device - showing the latest")
        inv = fold_invoice(ctx.load(_INVOICE, rcpt.invoiceId))
        line = inv.lines.get(data.lineId)
        if line is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such line on this bill")
        batches = [{"batchNo": b["batchNo"], "exp": b["exp"], "mrp": int(b.get("mrp") or 0),
                    "receivedQty": rcpt.total(data.lineId, b["batchNo"])}
                   for b in _known_batches(line, rcpt)]
        batches = [b for b in batches if b["receivedQty"] > 0]
        if not batches:
            if not _key(line.batchNo):
                raise DomainRejection(ErrorCode.INVALID_BATCH, "receiving.confirmLine",
                                      "nothing was counted for this line - count it, or mark it not arrived on the PC")
            batches = [{"batchNo": line.batchNo, "exp": line.exp, "mrp": line.mrp, "receivedQty": 0}]  # did not arrive
        for b in batches:
            if b["receivedQty"] and b["mrp"] <= 0:
                raise DomainRejection(ErrorCode.VALIDATION_FAILED, "INV-14",
                                      f"batch {b['batchNo']} has no MRP - scan its MRP or enter it on the PC")
        breakdown = {key: dict(devices) for key, devices in rcpt.counts.get(data.lineId, {}).items()}
        ev = line_verified(ctx, data.receiptId, data.lineId, batches, counts=breakdown, source="devices")
        return HandlerResult(events=[ev], result={
            "ok": True, "receivedQty": sum(b["receivedQty"] for b in batches), "batches": len(batches),
        })


class GetSummaryQuery:
    """`receiving.getSummary {receiptId}` — the one screen for the delivery boy waiting
    to have his copy signed: what is checked, short, over, different, still open."""

    name = "receiving.getSummary"

    def read(self, params: dict, session: Session) -> dict | None:
        receipt = session.get(ReceiptRow, params.get("receiptId") or "")
        if receipt is None:
            return None
        rcpt = fold_receipt(EventStore.stream(session, _RECEIPT, receipt.receipt_id))
        inv = fold_invoice(EventStore.stream(session, _INVOICE, receipt.invoice_id))
        out = {"receiptId": receipt.receipt_id, "status": receipt.status, "lines": len(inv.lines),
               "checked": 0, "notChecked": 0, "recount": len(rcpt.recounted), "short": [], "over": [],
               "batchDiffers": [], "undecidedScans": len(rcpt.undecided),
               "discrepancies": len(list(session.execute(
                   select(DiscrepancyRow.discrepancy_id).where(DiscrepancyRow.receipt_id == receipt.receipt_id)
               ).scalars()))}
        for line in inv.lines.values():
            found = rcpt.verified.get(line.lineId)
            if found is None:
                out["notChecked"] += 1
                continue
            out["checked"] += 1
            received = sum(b["receivedQty"] for b in found)
            item = {"lineId": line.lineId, "medName": line.medName, "ordered": line.orderedQty, "received": received}
            if received < line.orderedQty:
                out["short"].append({**item, "qty": line.orderedQty - received})
            elif received > line.orderedQty:
                out["over"].append({**item, "qty": received - line.orderedQty})      # free goods or a scheme?
            if any(_key(b["batchNo"]) != _key(line.batchNo) for b in found if b["receivedQty"] > 0):
                out["batchDiffers"].append({**item, "batches": [b["batchNo"] for b in found]})
        out["ready"] = (out["notChecked"] == 0 and not out["recount"] and not out["undecidedScans"]
                        and receipt.status in ("opened", "verifying"))
        return out


class FindElsewhereQuery:
    """`receiving.findElsewhere` — another open bill that has this medicine or batch:
    the strip probably came from that bill's crate."""

    name = "receiving.findElsewhere"

    def read(self, params: dict, session: Session) -> dict | None:
        med_id = params.get("medId") or ""
        batch = _key(params.get("batchNo") or "")
        if not med_id and not batch:
            return None
        rows = session.execute(
            select(InvoiceLineRow, InvoiceRow, ReceiptRow)
            .join(InvoiceRow, InvoiceRow.invoice_id == InvoiceLineRow.invoice_id)
            .join(ReceiptRow, ReceiptRow.invoice_id == InvoiceLineRow.invoice_id)
            .where(ReceiptRow.status.in_(("opened", "verifying")),
                   ReceiptRow.receipt_id != (params.get("excludeReceiptId") or ""))
            .order_by(InvoiceRow.date.desc())
        ).all()
        for line, invoice, receipt in rows:
            batches = {_key(line.batch_no)} | {_key(b.get("batchNo", "")) for b in json.loads(line.batches_json or "[]")}
            if (batch and batch in batches) or (med_id and line.med_id == med_id):
                return {"receiptId": receipt.receipt_id, "invoiceId": invoice.invoice_id, "invoiceNo": invoice.invoice_no,
                        "distributor": invoice.distributor, "lineId": line.line_id, "medName": line.med_name}
        return None
