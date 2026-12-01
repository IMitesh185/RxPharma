"""Receiving command handlers + read queries (Module 01). `acceptGoods` is the
transactional boundary that turns verified lines into `BatchLotReceived` (the
only doorway for stock + provenance). A partial receipt is first-class: accept
what came, keep the shortfall open as a Discrepancy + expected Credit Note (O-8).
Human verification is required before accept (ADR-017); no batch is ever created
from an unverified line."""
from __future__ import annotations

import json
from datetime import date

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m2 import (
    AcceptGoodsInput,
    BindLineInput,
    DiscrepancyView,
    ExpectCreditNoteInput,
    ImportInvoiceInput,
    InboundView,
    InvoiceLineView,
    InvoiceView,
    LineBatchView,
    OpenReceiptInput,
    RaiseDiscrepancyInput,
    ReceiptView,
    VerifyLineInput,
)
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.event_store import EventStore, NewEvent
from ...kernel.names import party_key
from .aggregate import fold_discrepancy, fold_invoice, fold_receipt
from . import arrivals, provisional
from .projectors import DiscrepancyRow, InvoiceLineRow, InvoiceRow, ReceiptRow, outcomes_for

_INVOICE = "invoice"
_RECEIPT = "receipt"
_DISCREPANCY = "discrepancy"
_BATCHLOT = "batchlot"


def _coherent_expiry(exp: str, today: str) -> bool:
    try:
        date.fromisoformat(exp)
    except ValueError:
        return False
    return exp >= today  # not already expired on arrival (INV-4)


def _bind_line(ctx: HandlerContext, ln, distributor: str = "") -> tuple[str, str]:  # noqa: ANN001
    """Correct a purchase-bill line at the source: bind it to the product it
    already refers to. A line that names a known product keeps it; a line carrying a
    distributor item code that a person has already confirmed lands on that product;
    a line with no (or unknown) id but a name is resolved to the canonical product --
    so a bill that says "Crocin 650mg" lands on our existing "Crocin 650" instead of
    forking a new medId. Unresolved names are left blank for the pharmacist to map (the
    verify gate already stops a blind accept)."""
    med_id = ln.medId
    if med_id and ctx.query("inventory.getProduct", {"id": med_id}) is not None:
        return med_id, ""
    if ln.productCode and distributor:
        learned = ctx.query("ledger.resolveProductCode", {"distributor": distributor, "code": ln.productCode})
        product = ctx.query("inventory.getProduct", {"id": learned["productId"]}) if learned else None
        if product:
            return learned["productId"], product.get("brand", "")
    if ln.medName:
        alias = ctx.query("ledger.resolveName", {"name": ln.medName})     # a spelling the pharmacist has already settled
        product = ctx.query("inventory.getProduct", {"id": alias["productId"]}) if alias else None
        if product:
            return alias["productId"], product.get("brand", "")
        res = ctx.query("inventory.resolveProduct", {"name": ln.medName, "threshold": 0.95})
        best = (res or {}).get("best")
        if best:
            return best["productId"], best["brand"]
    return med_id, ""


class ImportInvoiceHandler:
    name = "receiving.importInvoice"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        try:
            data = ImportInvoiceInput(**(payload or {}))
        except Exception as exc:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "invoice", str(exc)) from exc
        # The same bill is the same distributor + invoice number + date. The distributor is compared
        # as letters and digits (a PDF and a CSV of one bill spell the name differently), and two
        # different GSTINs mean two different distributors that happen to number bills alike.
        same_bill = [
            row for row in ctx.session.execute(
                select(InvoiceRow).where(InvoiceRow.invoice_no == data.invoiceNo, InvoiceRow.date == data.date)
            ).scalars()
            if party_key(row.distributor) == party_key(data.distributor)
            and not (row.vendor_gstin and data.vendorGstin and row.vendor_gstin != data.vendorGstin.strip().upper())
        ]
        if same_bill:
            raise DomainRejection(ErrorCode.DUPLICATE_INVOICE, "receiving.dedupe",
                                  f"invoice {data.invoiceNo} from {data.distributor} already imported")
        invoice_id = data.invoiceId or ctx.idgen.uuid7()
        lines = []
        for ln in data.lines:
            med_id, matched_brand = _bind_line(ctx, ln, data.distributor)
            lines.append({
                "lineId": ctx.idgen.uuid7(), "medId": med_id, "medName": ln.medName,
                "orderedQty": ln.orderedQty, "batchNo": ln.batchNo, "exp": ln.exp,
                "mrp": ln.mrp, "rate": ln.rate, "confidence": ln.confidence,
                "gstRateBps": ln.gstRateBps,
                "matchedBrand": matched_brand,
                "freeQty": ln.freeQty, "taxable": ln.taxable, "hsn": ln.hsn,
                "productCode": ln.productCode, "mfr": ln.mfr,
            })
        amount = sum(ln.rate * ln.orderedQty for ln in data.lines)
        ev = NewEvent(_INVOICE, invoice_id, "InvoiceImported", {
            "invoiceId": invoice_id, "distributor": data.distributor, "invoiceNo": data.invoiceNo,
            "date": data.date, "source": data.source, "amount": amount, "lines": lines,
            "vendorGstin": data.vendorGstin, "buyerGstin": data.buyerGstin, "provisional": data.provisional,
        })
        events = [ev]
        if data.provisional:           # the bill's lines go on sale as unchecked stock
            for ln in lines:
                events += provisional.lot_events(
                    ctx, invoice_id=invoice_id, distributor=data.distributor, invoice_no=data.invoiceNo,
                    invoice_date=data.date, line_id=ln["lineId"], med_id=ln["medId"], batch_no=ln["batchNo"],
                    exp=ln["exp"], mrp=ln["mrp"], packs=ln["orderedQty"] + ln["freeQty"])
        return HandlerResult(events=events, result={"invoiceId": invoice_id, "lineIds": [ln["lineId"] for ln in lines]})


class OpenReceiptHandler:
    name = "receiving.openReceipt"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = OpenReceiptInput(**payload)
        inv = fold_invoice(ctx.load(_INVOICE, data.invoiceId))
        if not inv.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "invoice", "no such invoice")
        receipt_id = data.receiptId or ctx.idgen.uuid7()
        ev = NewEvent(_RECEIPT, receipt_id, "GoodsReceiptOpened", {
            "receiptId": receipt_id, "invoiceId": data.invoiceId,
        })
        return HandlerResult(events=[ev], result={"receiptId": receipt_id})


class BindLineHandler:
    """Say which medicine a bill line actually names.

    Import binds what it can recognise; a name it has never seen (or one the OCR
    mangled) is left blank rather than guessed. This is where the pharmacist
    settles it — without which the goods cannot become stock, because stock is
    always stock OF something.
    """
    name = "receiving.bindLine"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = BindLineInput(**(payload or {}))
        inv = fold_invoice(ctx.load(_INVOICE, data.invoiceId))
        if not inv.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "invoice", "no such invoice")
        if data.lineId not in inv.lines:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such invoice line")
        if inv.status == "accepted":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "invoice.status",
                                  "invoice already accepted")
        product = ctx.query("inventory.getProduct", {"id": data.medId})
        if product is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "product", "no such medicine")
        ln = inv.lines[data.lineId]
        ev = NewEvent(_INVOICE, data.invoiceId, "LineBound", {
            "invoiceId": data.invoiceId, "lineId": data.lineId, "medId": data.medId,
            "matchedBrand": product.get("brand", ""),
        })
        events = [ev]
        # Learn this distributor spelling once confirmed by the pharmacist so future bills match automatically.
        if ln.medName:
            from ..ledger.catalogue import name_key
            nk = name_key(ln.medName)
            if nk:
                events.append(NewEvent("catalogue", "names", "ProductNameConfirmed", {
                    "name": ln.medName.strip(), "nameKey": nk, "action": "same", "productId": data.medId,
                }))
        # Enrich any missing master fields (HSN, GST, manufacturer) from the bill line.
        if (ln.hsn and not product.get("hsn")) or (ln.gstRateBps and not product.get("gstRateBps")) or (ln.mfr and not product.get("mfr")):
            events.append(NewEvent("product", data.medId, "ProductMasterEnriched", {
                "productId": data.medId, "hsn": ln.hsn or "", "gstRateBps": int(ln.gstRateBps or 0), "mfr": ln.mfr or "",
            }))
        if inv.provisional:            # now that the line names a medicine it can go on sale as unchecked stock
            events += provisional.lot_events(
                ctx, invoice_id=data.invoiceId, distributor=inv.distributor, invoice_no=inv.invoiceNo,
                invoice_date=inv.date, line_id=data.lineId, med_id=data.medId, batch_no=ln.batchNo, exp=ln.exp,
                mrp=ln.mrp, packs=ln.orderedQty + ln.freeQty)
        return HandlerResult(events=events, result={"ok": True, "brand": product.get("brand", "")})


def line_verified(ctx: HandlerContext, receipt_id: str, line_id: str, batches: list[dict], **extra) -> NewEvent:
    """The checked line, after the rules every checked line obeys (shared by the
    check screen's verifyLine and a phone's confirmLine): a batch number on every
    batch, no batch twice, and a coherent expiry that has not passed (INV-4)."""
    today = ctx.clock.wall_iso()[:10]
    seen: set[str] = set()
    for b in batches:
        if not b["batchNo"]:
            raise DomainRejection(ErrorCode.INVALID_BATCH, "batchNo", "batch number required")
        if b["batchNo"] in seen:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "batches",
                                  f"batch {b['batchNo']} listed twice on one line \u2014 combine the quantities")
        seen.add(b["batchNo"])
        if not _coherent_expiry(b["exp"], today):
            raise DomainRejection(ErrorCode.INVALID_EXPIRY, "INV-4",
                                  "expiry must be a coherent, non-past date (raise a discrepancy for expired stock)")
    first = batches[0]
    return NewEvent(_RECEIPT, receipt_id, "LineVerified", {
        "receiptId": receipt_id, "lineId": line_id, "batches": batches,
        # The first batch is mirrored flat so a reader that predates split lines
        # still sees a coherent line rather than nothing.
        "batchNo": first["batchNo"], "exp": first["exp"], "mrp": first["mrp"],
        "receivedQty": sum(b["receivedQty"] for b in batches),
        **extra,
    })


class VerifyLineHandler:
    name = "receiving.verifyLine"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = VerifyLineInput(**payload)
        rcpt = fold_receipt(ctx.load(_RECEIPT, data.receiptId))
        if not rcpt.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "receipt", "no such receipt")
        if rcpt.status.startswith("accepted"):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "receipt.status", "receipt already accepted")
        inv = fold_invoice(ctx.load(_INVOICE, rcpt.invoiceId))
        if data.lineId not in inv.lines:
            raise DomainRejection(ErrorCode.NOT_FOUND, "line", "no such invoice line")
        current = rcpt.line_versions.get(data.lineId, 0)
        if data.baseVersion is not None and data.baseVersion != current:
            raise DomainRejection(ErrorCode.STALE_VERSION, "receiving.lineVersion",
                                  "this line was changed on another device - showing the latest")

        batches = [b.model_dump() for b in data.batches] or [{
            "batchNo": data.batchNo, "exp": data.exp, "mrp": data.mrp, "receivedQty": data.receivedQty,
        }]
        ev = line_verified(ctx, data.receiptId, data.lineId, batches)
        return HandlerResult(events=[ev], result={"ok": True, "batches": len(batches)})


class RaiseDiscrepancyHandler:
    name = "receiving.raiseDiscrepancy"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RaiseDiscrepancyInput(**payload)
        rcpt = fold_receipt(ctx.load(_RECEIPT, data.receiptId))
        if not rcpt.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "receipt", "no such receipt")
        if rcpt.status.startswith("accepted"):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "receipt.status", "receipt already accepted")
        discrepancy_id = ctx.idgen.uuid7()
        ev = NewEvent(_DISCREPANCY, discrepancy_id, "DiscrepancyRaised", {
            "discrepancyId": discrepancy_id, "receiptId": data.receiptId, "lineId": data.lineId,
            "kind": data.kind, "qty": data.qty, "note": data.note,
        })
        return HandlerResult(events=[ev], result={"discrepancyId": discrepancy_id})


class ExpectCreditNoteHandler:
    name = "receiving.expectCreditNote"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ExpectCreditNoteInput(**payload)
        disc = fold_discrepancy(ctx.load(_DISCREPANCY, data.discrepancyId))
        if not disc.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "discrepancy", "no such discrepancy")
        if disc.status != "raised":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "discrepancy.status",
                                  f"discrepancy is {disc.status}")
        receipt = ctx.query("receiving.getReceipt", {"id": disc.receipt_id})
        distributor = receipt["invoice"]["distributor"] if receipt and receipt.get("invoice") else ""
        ev = NewEvent(_DISCREPANCY, data.discrepancyId, "CreditNoteExpected", {
            "discrepancyId": data.discrepancyId, "amount": data.amount, "distributor": distributor,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class AcceptGoodsHandler:
    name = "receiving.acceptGoods"
    context = "receiving"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = AcceptGoodsInput(**payload)
        rcpt = fold_receipt(ctx.load(_RECEIPT, data.receiptId))
        if not rcpt.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "receipt", "no such receipt")
        if rcpt.status.startswith("accepted"):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "receipt.status", "receipt already accepted")
        if data.expectedVersion is not None and data.expectedVersion != rcpt.version:
            raise DomainRejection(ErrorCode.STALE_VERSION, "receiving.receiptVersion",
                                  "this bill changed on another device - review it before adding to stock")
        inv = fold_invoice(ctx.load(_INVOICE, rcpt.invoiceId))

        accepted = [(lid, [b for b in line_batches if b["receivedQty"] > 0])
                    for lid, line_batches in rcpt.verified.items()]
        accepted = [(lid, line_batches) for lid, line_batches in accepted if line_batches]
        if not accepted:
            raise DomainRejection(ErrorCode.NOTHING_TO_ACCEPT, "receiving.gate",
                                  "no verified line with a received quantity — nothing to accept")
        # Every line is said for before anything reaches stock - a line that did not
        # arrive is checked with 0, which keeps the shortfall on the record. The
        # receiving screen always required this; the backend now does too, so a
        # phone or a second PC is held to the same rule.
        unchecked = [line_id for line_id in inv.lines if line_id not in rcpt.verified]
        if unchecked:
            raise DomainRejection(ErrorCode.LINE_NOT_VERIFIED, "ADR-017",
                                  f"{len(unchecked)} line(s) not checked yet - check them, with 0 if they did not arrive")
        # Nothing photographed for this bill may be left behind: a scan nobody has
        # decided on, or one a phone took but has not managed to send yet.
        if rcpt.recounted:
            raise DomainRejection(ErrorCode.STALE_VERSION, "receiving.recount",
                                  f"{len(rcpt.recounted)} line(s) were recounted after they were checked - check them again")
        if rcpt.undecided:
            raise DomainRejection(ErrorCode.SCANS_PENDING, "receiving.scans",
                                  f"{len(rcpt.undecided)} scan(s) on this bill still need a decision")

        events: list[NewEvent] = []
        sellable: list[NewEvent] = []
        batches: list[dict] = []
        closing: list[tuple] = []
        for line_id, line_batches in accepted:
            line = inv.lines.get(line_id)
            if line is None:
                continue
            if ctx.query("inventory.getProduct", {"id": line.medId}) is None:
                raise DomainRejection(ErrorCode.NOT_FOUND, "product",
                                      f"catalogue product {line.medId} before accepting")
            product = ctx.query("inventory.getProduct", {"id": line.medId})
            # The invoice counts packs (strips for tablets and capsules); stock is kept in
            # base units (tablets). The conversion happens here, once, with the product's
            # tablets-per-strip, and the event keeps both numbers for the record.
            pack = max(int(product.get("packSize") or 1), 1)
            # A line that was put on sale before it was checked has a provisional lot. If the batch on
            # the strip is the batch on the bill the lot is confirmed (and its quantity corrected); the
            # rest of the line, if it arrived as more batches, becomes ordinary lots.
            rec = provisional.reconcile(ctx, line_id, line_batches, pack) if inv.provisional else None
            if rec is not None and rec.matched is not None:
                events.extend(rec.confirm)
                batches.append({"lineId": line_id, "batchId": rec.batch_id, "medId": line.medId,
                                "batchNo": rec.matched["batchNo"],
                                "qty": rec.matched["receivedQty"] * pack, "packs": rec.matched["receivedQty"],
                                "packSize": pack})
                line_batches = [b for b in line_batches if b is not rec.matched]
            made: list[tuple[str, int]] = []
            # One lot per batch: a line that arrived as two batches becomes two
            # lots, each traceable to this same bill.
            for v in line_batches:
                batch_id = ctx.idgen.uuid7()
                made.append((batch_id, v["receivedQty"] * pack))
                events.append(NewEvent(_BATCHLOT, batch_id, "BatchLotReceived", {
                    "batchId": batch_id, "productId": line.medId, "batchNo": v["batchNo"], "mfg": "",
                    "exp": v["exp"], "mrp": v["mrp"], "qty": v["receivedQty"] * pack,
                    "receivedPacks": v["receivedQty"], "packSize": pack,
                    "sourceInvoiceId": rcpt.invoiceId, "distributor": inv.distributor,
                    "invoiceNo": inv.invoiceNo, "invoiceDate": inv.date,
                }))
                # Checked goods are sellable at once at every counter; the shelf
                # location can be recorded later (inventory.place). Emitted after
                # every lot exists, so read models write the new lots in one batch.
                sellable.append(NewEvent(_BATCHLOT, batch_id, "BatchMarkedSaleable", {
                    "batchId": batch_id, "locationId": None,
                }))
                batches.append({"lineId": line_id, "batchId": batch_id, "batchNo": v["batchNo"],
                                "medId": line.medId, "qty": v["receivedQty"] * pack,
                                "packs": v["receivedQty"], "packSize": pack})
            if rec is not None and rec.matched is None:        # the batch on the bill is not the batch that came
                closing.append((rec, made))
        # A line checked with nothing received never reaches the loop above, but may have been on sale.
        for line_id in inv.lines:
            if line_id not in dict(accepted) and inv.provisional:
                rec = provisional.reconcile(ctx, line_id, [], 1)
                if rec is not None:
                    closing.append((rec, []))
        for rec, made in closing:
            events.extend(rec.finish(ctx, made, "the goods were checked: " + ("another batch arrived" if made else "nothing arrived")))
        events.extend(sellable)
        events.extend(arrivals.customer_arrivals(ctx, batches))
        discrepancies = ctx.query("receiving.getDiscrepancies", {"receiptId": data.receiptId})
        with_discrepancy = bool(discrepancies)
        gross = sum(line.rate * line.orderedQty for line in inv.lines.values())  # what the invoice bills (payable)
        events.append(NewEvent(_RECEIPT, data.receiptId, "GoodsAccepted", {
            "receiptId": data.receiptId, "invoiceId": rcpt.invoiceId,
            "withDiscrepancy": with_discrepancy, "batchIds": [b["batchId"] for b in batches],
            "distributor": inv.distributor, "amount": gross,
        }))
        return HandlerResult(events=events, result={"batches": batches, "withDiscrepancy": with_discrepancy})


# --------------------------------------------------------------------------- #
# Queries                                                                       #
# --------------------------------------------------------------------------- #

def _invoice_view(session: Session, invoice_id: str, line_versions: dict[str, int] | None = None) -> dict | None:
    inv = session.get(InvoiceRow, invoice_id)
    if inv is None:
        return None
    versions = line_versions or {}
    lines = list(session.execute(
        select(InvoiceLineRow).where(InvoiceLineRow.invoice_id == invoice_id).order_by(InvoiceLineRow.id)
    ).scalars())
    return InvoiceView(
        invoiceId=inv.invoice_id, distributor=inv.distributor, invoiceNo=inv.invoice_no, date=inv.date,
        amount=inv.amount, status=inv.status, source=inv.source,
        lines=[
            InvoiceLineView(
                lineId=l.line_id, medId=l.med_id, medName=l.med_name, orderedQty=l.ordered_qty, freeQty=l.free_qty,
                batchNo=l.batch_no, exp=l.exp, mrp=l.mrp, rate=l.rate,
                hsn=l.hsn or "", gstRateBps=int(l.gst_rate_bps or 0), mfr=l.mfr or "",
                verified=l.verified,
                receivedQty=l.received_qty, confidence=l.confidence, matchedBrand=l.matched_brand,
                batches=[LineBatchView(**b) for b in json.loads(l.batches_json or "[]")],
                version=versions.get(l.line_id, 0),
            )
            for l in lines
        ],
    ).model_dump()


def _discrepancy_views(session: Session, receipt_id: str) -> list[dict]:
    rows = list(session.execute(
        select(DiscrepancyRow).where(DiscrepancyRow.receipt_id == receipt_id)
    ).scalars())
    decided = outcomes_for(session, [d.discrepancy_id for d in rows])
    return [
        DiscrepancyView(
            discrepancyId=d.discrepancy_id, receiptId=d.receipt_id, lineId=d.line_id, kind=d.kind,
            qty=d.qty, status=d.status, expectedCn=d.expected_cn, note=d.note,
            outcome=decided[d.discrepancy_id].outcome if d.discrepancy_id in decided else "",
            outcomeNote=decided[d.discrepancy_id].note if d.discrepancy_id in decided else "",
        ).model_dump()
        for d in rows
    ]


class GetInboundQuery:
    name = "receiving.getInbound"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(
            select(InvoiceRow).where(InvoiceRow.status != "accepted").order_by(InvoiceRow.date.desc())
        ).scalars()
        out = []
        for inv in rows:
            count = session.execute(
                select(InvoiceLineRow).where(InvoiceLineRow.invoice_id == inv.invoice_id)
            ).scalars().all()
            out.append(InboundView(
                invoiceId=inv.invoice_id, distributor=inv.distributor, invoiceNo=inv.invoice_no,
                date=inv.date, status=inv.status, lineCount=len(count),
            ).model_dump())
        return out


class GetOpenReceiptsQuery:
    name = "receiving.getOpenReceipts"

    def read(self, params: dict, session: Session) -> list[dict]:
        progress = select(
            InvoiceLineRow.invoice_id,
            func.count(InvoiceLineRow.line_id).label("line_count"),
            func.sum(case((InvoiceLineRow.verified.is_(True), 1), else_=0)).label("checked_count"),
        ).group_by(InvoiceLineRow.invoice_id).subquery()
        rows = session.execute(
            select(ReceiptRow, InvoiceRow, progress.c.line_count, progress.c.checked_count)
            .join(InvoiceRow, InvoiceRow.invoice_id == ReceiptRow.invoice_id)
            .outerjoin(progress, progress.c.invoice_id == ReceiptRow.invoice_id)
            .where(ReceiptRow.status.in_(("opened", "verifying")))
            .order_by(InvoiceRow.date, ReceiptRow.receipt_id)
        ).all()
        return [{
            "receiptId": receipt.receipt_id, "invoiceId": receipt.invoice_id, "status": receipt.status,
            "invoiceNo": invoice.invoice_no, "distributor": invoice.distributor, "date": invoice.date,
            "lineCount": int(line_count or 0), "checkedCount": int(checked_count or 0),
        } for receipt, invoice, line_count, checked_count in rows]


class GetReceiptQuery:
    name = "receiving.getReceipt"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(ReceiptRow, params["id"])
        if row is None:
            return None
        state = fold_receipt(EventStore.stream(session, _RECEIPT, row.receipt_id))
        return ReceiptView(
            receiptId=row.receipt_id, invoiceId=row.invoice_id, status=row.status,
            invoice=_invoice_view(session, row.invoice_id, state.line_versions),
            discrepancies=_discrepancy_views(session, row.receipt_id),
            version=state.version,
        ).model_dump()


class GetDiscrepanciesQuery:
    name = "receiving.getDiscrepancies"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(DiscrepancyRow)
        if params.get("receiptId"):
            stmt = stmt.where(DiscrepancyRow.receipt_id == params["receiptId"])
        if params.get("status"):
            stmt = stmt.where(DiscrepancyRow.status == params["status"])
        rows = list(session.execute(stmt.order_by(DiscrepancyRow.discrepancy_id)).scalars())
        decided = outcomes_for(session, [d.discrepancy_id for d in rows])
        return [
            DiscrepancyView(
                discrepancyId=d.discrepancy_id, receiptId=d.receipt_id, lineId=d.line_id, kind=d.kind,
                qty=d.qty, status=d.status, expectedCn=d.expected_cn, note=d.note,
                outcome=decided[d.discrepancy_id].outcome if d.discrepancy_id in decided else "",
                outcomeNote=decided[d.discrepancy_id].note if d.discrepancy_id in decided else "",
            ).model_dump()
            for d in rows
        ]


class GetInvoiceQuery:
    name = "receiving.getInvoice"

    def read(self, params: dict, session: Session) -> dict | None:
        return _invoice_view(session, params["id"])


class GetInvoicesByDistributorQuery:
    """Every purchase bill for a distributor (any status), newest first. The
    amount is the landed value Σ rate*orderedQty — the same figure Payments folds
    into a distributor's `gross` on GoodsAccepted — so a bill ledger reconciles
    against the payables. Feeds the distributor account screen."""

    name = "receiving.getInvoicesByDistributor"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(InvoiceRow)
        distributor = params.get("distributor")
        if distributor:
            stmt = stmt.where(InvoiceRow.distributor == distributor)
        rows = session.execute(
            stmt.order_by(InvoiceRow.date.desc(), InvoiceRow.invoice_id.desc())
        ).scalars().all()
        out = []
        for inv in rows:
            lines = session.execute(
                select(InvoiceLineRow).where(InvoiceLineRow.invoice_id == inv.invoice_id)
            ).scalars().all()
            out.append({
                "invoiceId": inv.invoice_id, "invoiceNo": inv.invoice_no, "distributor": inv.distributor,
                "date": inv.date, "status": inv.status,
                "amount": sum(l.rate * l.ordered_qty for l in lines), "lineCount": len(lines),
            })
        return out


class GetSupplyByProductQuery:
    """`receiving.getSupplyByProduct` — for each medicine, the distributor that
    last supplied it and the rate/MRP on that bill. Buying uses this to route a
    reorder to the right distributor and to price the order preview."""

    name = "receiving.getSupplyByProduct"

    def read(self, params: dict, session: Session) -> dict:
        rows = session.execute(
            select(
                InvoiceLineRow.med_id, InvoiceRow.distributor, InvoiceLineRow.rate,
                InvoiceLineRow.mrp, InvoiceRow.invoice_no, InvoiceRow.date,
            )
            .join(InvoiceRow, InvoiceRow.invoice_id == InvoiceLineRow.invoice_id)
            .where(InvoiceRow.status == "accepted", InvoiceLineRow.med_id != "")
            .order_by(InvoiceRow.date, InvoiceRow.invoice_id)   # ascending → latest overwrites
        ).all()
        out: dict[str, dict] = {}
        for med_id, distributor, rate, mrp, inv_no, date in rows:
            out[med_id] = {"distributor": distributor, "rate": rate, "mrp": mrp, "invoiceNo": inv_no, "date": date}
        return out


class GetFloatingMrpsQuery:
    """`receiving.getFloatingMrps` — latest MRP per medicine from unaccepted
    (floating/mail-imported/unverified) bills so customer requests with upfront
    payment flag the pharmacist to verify the incoming bill and show MRP delta."""

    name = "receiving.getFloatingMrps"

    def read(self, params: dict, session: Session) -> dict:
        rows = session.execute(
            select(
                InvoiceLineRow.med_id, InvoiceLineRow.med_name, InvoiceRow.invoice_id,
                InvoiceRow.invoice_no, InvoiceRow.distributor, InvoiceRow.date,
                InvoiceRow.status, InvoiceLineRow.verified, InvoiceLineRow.mrp,
            )
            .join(InvoiceRow, InvoiceRow.invoice_id == InvoiceLineRow.invoice_id)
            .where(InvoiceRow.status != "accepted", InvoiceLineRow.mrp > 0)
            .order_by(InvoiceRow.date, InvoiceRow.invoice_id, InvoiceLineRow.id)
        ).all()
        by_med_id: dict[str, dict] = {}
        by_name: dict[str, dict] = {}
        for med_id, med_name, inv_id, inv_no, dist, dt, status, verified, mrp in rows:
            entry = {
                "medId": med_id or "",
                "medName": med_name or "",
                "invoiceId": inv_id,
                "invoiceNo": inv_no,
                "distributor": dist,
                "date": dt,
                "status": status,
                "verified": bool(verified),
                "mrp": int(mrp),
            }
            if med_id:
                by_med_id[med_id] = entry
            if med_name:
                by_name[party_key(med_name)] = entry
        return {"byMedId": by_med_id, "byName": by_name}


class GetSuppliersForProductQuery:
    """`receiving.getSuppliersForProduct {medId}` — every distributor that has
    supplied this medicine (accepted bills only), each with the rate and MRP on
    their most recent bill. Buying's price/scheme comparison ranks these."""

    name = "receiving.getSuppliersForProduct"

    def read(self, params: dict, session: Session) -> list[dict]:
        med_id = params.get("medId") or params.get("id") or ""
        if not med_id:
            return []
        rows = session.execute(
            select(
                InvoiceRow.distributor, InvoiceLineRow.rate, InvoiceLineRow.mrp,
                InvoiceRow.invoice_no, InvoiceRow.date,
            )
            .join(InvoiceRow, InvoiceRow.invoice_id == InvoiceLineRow.invoice_id)
            .where(InvoiceRow.status == "accepted", InvoiceLineRow.med_id == med_id)
            .order_by(InvoiceRow.date, InvoiceRow.invoice_id)   # ascending → latest overwrites
        ).all()
        out: dict[str, dict] = {}
        for distributor, rate, mrp, inv_no, date in rows:
            out[distributor] = {"distributor": distributor, "rate": rate, "mrp": mrp, "invoiceNo": inv_no, "date": date}
        return list(out.values())


class OcrProposeQuery:
    """OCR draft proposal (Module 11) — a device read behind the port, wired in
    the composition root. Returns a draft invoice for the human to verify."""

    name = "receiving.ocrPropose"

    def __init__(self, ocr) -> None:  # noqa: ANN001
        self._ocr = ocr

    def read(self, params: dict, session: Session) -> dict:
        return self._ocr.parse(None)
