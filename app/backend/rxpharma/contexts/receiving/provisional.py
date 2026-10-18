"""Provisional stock: bill lines put on sale before the goods are checked (plan Phase 5, D8 and D10).

A bill brought in from the mailbox is the expected list. Each of its lines that can be sold (a medicine we
know, with a batch, an expiry and an MRP) becomes a *provisional lot*: sellable at once, tagged unverified,
recorded against the batch the bill printed. When the goods are checked and added to stock each lot is
either

* **confirmed** - the batch on the strip is the batch on the bill; the lot becomes an ordinary one and its
  quantity is corrected if fewer or more arrived. Sales already made simply stand; or
* **closed** - the batch is another one; the sales made from the lot are re-pointed to the lots that really
  arrived by compensating events, and the lot is voided. If nothing arrived the sales stay where they are and
  the lot is flagged for a count.

Nothing is ever deleted or edited: every step is an event, so the record shows what the bill said, what was
sold on that basis and how it was put right.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ...kernel.buses import HandlerContext
from ...kernel.event_store import NewEvent
from ...kernel.names import batch_key
from .aggregate import fold_lot

_BATCHLOT = "batchlot"
_SALE = "sale"


def lot_id(line_id: str) -> str:
    return f"prov-{line_id}"


def _sellable_expiry(exp: str, today: str) -> bool:
    try:
        date.fromisoformat(exp)
    except ValueError:
        return False
    return exp >= today


def lot_events(ctx: HandlerContext, *, invoice_id: str, distributor: str, invoice_no: str, invoice_date: str,
               line_id: str, med_id: str, batch_no: str, exp: str, mrp: int, packs: int) -> list[NewEvent]:
    """The events that put one unchecked bill line on sale, or none when it cannot be sold yet (no known
    medicine, no batch, no usable expiry, no MRP, nothing billed) or already is."""
    if not (med_id and batch_no and exp and mrp > 0 and packs > 0):
        return []
    if not _sellable_expiry(exp, ctx.clock.wall_iso()[:10]):
        return []
    product = ctx.query("inventory.getProduct", {"id": med_id})
    if product is None or ctx.load(_BATCHLOT, lot_id(line_id)):
        return []
    pack = max(int(product.get("packSize") or 1), 1)
    batch_id = lot_id(line_id)
    return [
        NewEvent(_BATCHLOT, batch_id, "BatchLotReceived", {
            "batchId": batch_id, "productId": med_id, "batchNo": batch_no, "mfg": "", "exp": exp, "mrp": mrp,
            "qty": packs * pack, "receivedPacks": packs, "packSize": pack, "sourceInvoiceId": invoice_id,
            "distributor": distributor, "invoiceNo": invoice_no, "invoiceDate": invoice_date,
            "provisional": True, "sourceLineId": line_id,
        }),
        NewEvent(_BATCHLOT, batch_id, "BatchMarkedSaleable", {"batchId": batch_id, "locationId": None}),
    ]


@dataclass
class Reconciled:
    """What checking one line did to the provisional lot it had put on sale."""
    batch_id: str
    lot: object
    matched: dict | None = None                       # the checked batch this lot became
    confirm: list[NewEvent] = field(default_factory=list)

    def finish(self, ctx: HandlerContext, new_lots: list[tuple[str, int]], why: str) -> list[NewEvent]:
        """A lot whose batch did not turn up: re-point its sales to the lot that did (the largest new one),
        then close it. ``new_lots`` is (batch id, units) of the lots made from the checked line."""
        events: list[NewEvent] = []
        target = max(new_lots, key=lambda l: l[1])[0] if new_lots else None
        if target:
            for sale in ctx.query("ledger.getLotSales", {"batchId": self.batch_id}) or []:
                events += [
                    NewEvent(_SALE, sale["saleId"], "SaleBatchCorrected", {
                        "saleId": sale["saleId"], "lineId": sale["lineId"], "fromBatchId": self.batch_id,
                        "toBatchId": target, "qty": sale["qty"], "reason": why}),
                    NewEvent(_BATCHLOT, target, "StockDecremented", {"batchId": target, "qty": sale["qty"]}),
                    NewEvent(_BATCHLOT, self.batch_id, "SaleStockReleased", {"batchId": self.batch_id, "qty": sale["qty"]}),
                ]
        events += [
            NewEvent(_BATCHLOT, self.batch_id, "LotQuantityCorrected", {
                "batchId": self.batch_id, "delta": -self.lot.received, "reason": why}),
            NewEvent(_BATCHLOT, self.batch_id, "ProvisionalLotClosed", {"batchId": self.batch_id, "reason": why}),
        ]
        return events


def reconcile(ctx: HandlerContext, line_id: str, checked: list[dict], pack: int) -> Reconciled | None:
    """Compare a line's provisional lot (if it has an open one) with the batches found when it was checked."""
    batch_id = lot_id(line_id)
    lot = fold_lot(ctx.load(_BATCHLOT, batch_id))
    if not lot.open:
        return None
    rec = Reconciled(batch_id, lot)
    rec.matched = next((b for b in checked if batch_key(b["batchNo"]) == batch_key(lot.batchNo)), None)
    if rec.matched is not None:
        got = rec.matched["receivedQty"] * pack
        rec.confirm.append(NewEvent(_BATCHLOT, batch_id, "BatchLotConfirmed", {
            "batchId": batch_id, "batchNo": rec.matched["batchNo"], "exp": rec.matched["exp"], "mrp": rec.matched["mrp"]}))
        if got != lot.received:
            rec.confirm.append(NewEvent(_BATCHLOT, batch_id, "LotQuantityCorrected", {
                "batchId": batch_id, "delta": got - lot.received, "reason": "counted against the goods"}))
    return rec
