"""Ledger context (Phase 3): the evidence that, for every product and batch,
``received (all bills) - sold +/- adjustments = on hand``, with the bills behind it
and a weighted-average cost.

Read side only. It folds facts the other contexts already record (accepted goods,
settled sales, stock adjustments, returns) into its own tables, so nothing about how
stock is received or sold changes. The ledger is pooled across distributors: the same
batch number of the same product, received on several bills, is one ledger row (batch
numbers are unique per product). The stock lots stay as they are; the ledger just
reads them together.

Cost is a weighted average per batch from the net taxable value of each bill line
(after scheme and cash discount, before GST) - not the printed rate. Computed when
asked, from the bill lines as they stand, so an amended bill is reflected at once.
"""
from __future__ import annotations

import json
import re

from sqlalchemy import Boolean, Integer, String, delete, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.db import Base
from ...kernel.event_store import EventRow
from ...kernel.names import batch_key, party_key
from ..inventory.projectors import BatchLotRow, HoldingRow, ProductRow
from . import catalogue  # noqa: E402,F401  (defines the ldg_name_aliases table: it must exist before the database is created)

RECEIVED, SOLD, ADJUSTED, WITHDRAWN = "received", "sold", "adjusted", "withdrawn"



class PurchaseLineRow(Base):
    """One line of a purchase bill as imported, with the figures cost is worked from."""
    __tablename__ = "ldg_purchase_lines"

    line_id: Mapped[str] = mapped_column(String, primary_key=True)
    invoice_id: Mapped[str] = mapped_column(String, index=True)
    distributor: Mapped[str] = mapped_column(String, default="")
    party_key: Mapped[str] = mapped_column(String, index=True, default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)      # a person checked this line against the goods
    invoice_no: Mapped[str] = mapped_column(String, default="")
    invoice_date: Mapped[str] = mapped_column(String, default="")
    med_id: Mapped[str] = mapped_column(String, index=True, default="")
    med_name: Mapped[str] = mapped_column(String, default="")
    batch_no: Mapped[str] = mapped_column(String, default="")
    batch_key: Mapped[str] = mapped_column(String, index=True, default="")
    ordered_qty: Mapped[int] = mapped_column(Integer, default=0)       # packs billed
    free_qty: Mapped[int] = mapped_column(Integer, default=0)          # packs given free
    rate: Mapped[int] = mapped_column(Integer, default=0)              # paise per pack as listed
    mrp: Mapped[int] = mapped_column(Integer, default=0)
    taxable: Mapped[int] = mapped_column(Integer, default=0)           # paise, whole line, 0 = not stated
    gst_bps: Mapped[int] = mapped_column(Integer, default=0)
    hsn: Mapped[str] = mapped_column(String, default="")
    product_code: Mapped[str] = mapped_column(String, default="")      # the distributor's own code
    mfr: Mapped[str] = mapped_column(String, default="")


class MovementRow(Base):
    """One change to the stock of one lot, in base units (tablets for tablets)."""
    __tablename__ = "ldg_movements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String, index=True)
    batch_id: Mapped[str] = mapped_column(String, index=True)
    product_id: Mapped[str] = mapped_column(String, index=True)
    batch_key: Mapped[str] = mapped_column(String, index=True)
    batch_no: Mapped[str] = mapped_column(String, default="")
    kind: Mapped[str] = mapped_column(String)                           # received | sold | adjusted | withdrawn
    qty: Mapped[int] = mapped_column(Integer)                           # signed
    packs: Mapped[int] = mapped_column(Integer, default=0)              # received: packs counted in
    pack_size: Mapped[int] = mapped_column(Integer, default=1)
    ref_id: Mapped[str] = mapped_column(String, default="")             # invoice id or sale id
    doc: Mapped[str] = mapped_column(String, default="")                # invoice no or bill no
    party: Mapped[str] = mapped_column(String, default="")              # distributor
    price: Mapped[int] = mapped_column(Integer, default=0)              # sold: paise per pack
    note: Mapped[str] = mapped_column(String, default="")
    at: Mapped[str] = mapped_column(String, default="")
    line_id: Mapped[str] = mapped_column(String, index=True, default="")   # sold: the sale line


class LedgerProjector:
    name = "ldg_ledger"
    context = "ledger"
    version = 2          # v2: sale lines are kept on movements, so a sale can be re-pointed to another batch
    backfill = True          # fill from history the first time, not only from new events

    _TYPES = ("InvoiceImported", "LineBound", "LineVerified", "LineAmended", "BatchLotReceived", "SaleSettled",
              "InventoryAdjusted", "BatchReturned", "BatchDisposed", "LotQuantityCorrected", "BatchLotConfirmed",
              "BatchLotCorrected", "SaleBatchCorrected")

    def handles(self, event_type: str) -> bool:
        return event_type in self._TYPES

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "InvoiceImported":
            self._invoice(session, p)
        elif ev.type == "LineBound":
            row = session.get(PurchaseLineRow, p["lineId"])
            if row is not None:
                row.med_id = p["medId"]
        elif ev.type == "LineVerified":
            row = session.get(PurchaseLineRow, p["lineId"])
            if row is not None:
                row.verified = True
        elif ev.type == "LineAmended":
            row = session.get(PurchaseLineRow, p["lineId"])
            if row is not None:
                columns = {"orderedQty": "ordered_qty", "freeQty": "free_qty", "batchNo": "batch_no", "mrp": "mrp",
                           "rate": "rate", "taxable": "taxable", "gstRateBps": "gst_bps"}
                for key, value in p.get("actual", {}).items():
                    if key in columns:
                        setattr(row, columns[key], value)
                row.batch_key = batch_key(row.batch_no)
        elif ev.type == "BatchLotReceived":
            self._received(session, ev, p)
        elif ev.type == "SaleSettled":
            self._sold(session, ev, p)
        elif ev.type == "InventoryAdjusted":
            self._move(session, ev, p["batchId"], ADJUSTED, int(p["delta"]), note=p.get("reason", ""))
        elif ev.type == "LotQuantityCorrected":
            self._move(session, ev, p["batchId"], ADJUSTED, int(p["delta"]), note=p.get("reason", "counted against the goods"))
            origin = session.execute(select(MovementRow).where(
                MovementRow.batch_id == p["batchId"], MovementRow.kind == RECEIVED)).scalars().first()
            if origin is not None and origin.pack_size:
                origin.packs = max(0, origin.packs + int(p["delta"]) // origin.pack_size)
        elif ev.type in ("BatchLotConfirmed", "BatchLotCorrected"):
            if p.get("batchNo"):                                   # the batch was spelt differently on the strip
                for mv in session.execute(select(MovementRow).where(MovementRow.batch_id == p["batchId"])).scalars():
                    mv.batch_no, mv.batch_key = p["batchNo"], batch_key(p["batchNo"])
        elif ev.type == "SaleBatchCorrected":
            was = session.execute(select(MovementRow).where(
                MovementRow.kind == SOLD, MovementRow.line_id == p["lineId"], MovementRow.batch_id == p["fromBatchId"])
            ).scalars().first()
            kept = dict(ref_id=p["saleId"], doc=was.doc if was else "", price=was.price if was else 0, line_id=p["lineId"])
            self._move(session, ev, p["fromBatchId"], SOLD, int(p["qty"]), note="re-pointed to the batch that arrived", **kept)
            self._move(session, ev, p["toBatchId"], SOLD, -int(p["qty"]), note="re-pointed from the batch on the bill", **kept)
        elif ev.type in ("BatchReturned", "BatchDisposed"):
            left = self._on_hand(session, p["batchId"])
            if left:
                self._move(session, ev, p["batchId"], WITHDRAWN, -left,
                           note="returned to the distributor" if ev.type == "BatchReturned" else p.get("reason", "disposed"))

    def reset(self, session: Session) -> None:
        session.execute(delete(PurchaseLineRow))
        session.execute(delete(MovementRow))

    # -- folding -------------------------------------------------------------------------
    @staticmethod
    def _invoice(session: Session, p: dict) -> None:
        for ln in p.get("lines", []):
            if session.get(PurchaseLineRow, ln["lineId"]) is not None:
                continue
            session.add(PurchaseLineRow(
                line_id=ln["lineId"], invoice_id=p["invoiceId"], distributor=p.get("distributor", ""),
                party_key=party_key(p.get("distributor", "")),
                invoice_no=p.get("invoiceNo", ""), invoice_date=p.get("date", ""), med_id=ln.get("medId", ""),
                med_name=ln.get("medName", ""), batch_no=ln.get("batchNo", ""), batch_key=batch_key(ln.get("batchNo", "")),
                ordered_qty=int(ln.get("orderedQty", 0)), free_qty=int(ln.get("freeQty", 0) or 0),
                rate=int(ln.get("rate", 0) or 0), mrp=int(ln.get("mrp", 0) or 0), taxable=int(ln.get("taxable", 0) or 0),
                gst_bps=int(ln.get("gstRateBps") or 0), hsn=ln.get("hsn", "") or "",
                product_code=ln.get("productCode", "") or "", mfr=ln.get("mfr", "") or "",
            ))

    @staticmethod
    def _on_hand(session: Session, batch_id: str) -> int:
        return int(session.execute(select(func.coalesce(func.sum(MovementRow.qty), 0))
                                   .where(MovementRow.batch_id == batch_id)).scalar() or 0)

    @staticmethod
    def _received(session: Session, ev: EventRow, p: dict) -> None:
        if session.execute(select(MovementRow.id).where(MovementRow.event_id == ev.event_id)).first():
            return
        session.add(MovementRow(
            event_id=ev.event_id, batch_id=p["batchId"], product_id=p["productId"], batch_key=batch_key(p["batchNo"]),
            batch_no=p["batchNo"], kind=RECEIVED, qty=int(p["qty"]), packs=int(p.get("receivedPacks", 0) or 0),
            pack_size=int(p.get("packSize", 1) or 1), ref_id=p.get("sourceInvoiceId") or "", doc=p.get("invoiceNo", ""),
            party=p.get("distributor", ""), at=ev.wall,
        ))

    def _move(self, session: Session, ev: EventRow, batch_id: str, kind: str, qty: int, *, ref_id: str = "",
              doc: str = "", price: int = 0, note: str = "", line_id: str = "") -> None:
        origin = session.execute(select(MovementRow).where(MovementRow.batch_id == batch_id, MovementRow.kind == RECEIVED)
                                 ).scalars().first()
        if origin is None:
            return                      # a lot this ledger never saw arrive (cannot be placed on a product)
        session.add(MovementRow(
            event_id=ev.event_id, batch_id=batch_id, product_id=origin.product_id, batch_key=origin.batch_key,
            batch_no=origin.batch_no, kind=kind, qty=qty, pack_size=origin.pack_size, ref_id=ref_id, doc=doc,
            price=price, note=note, at=ev.wall, line_id=line_id,
        ))

    def _sold(self, session: Session, ev: EventRow, p: dict) -> None:
        for ln in p.get("lines", []):
            if ln.get("batchId"):
                self._move(session, ev, ln["batchId"], SOLD, -int(ln["qty"]), ref_id=p["saleId"],
                           doc=p.get("billNo", "") or "", price=int(ln.get("price", 0) or 0), line_id=ln.get("lineId", ""))


# ---- reading ------------------------------------------------------------------------------

def _cost(session: Session, received: list[MovementRow], med_id: str) -> dict:
    """Weighted-average cost per pack over every lot of the batch, from net taxable value."""
    total_cost = total_packs = 0.0
    basis = set()
    for mv in received:
        if not mv.packs or not mv.ref_id:
            continue
        lines = session.execute(select(PurchaseLineRow).where(
            PurchaseLineRow.invoice_id == mv.ref_id, PurchaseLineRow.batch_key == mv.batch_key)).scalars().all()
        if not lines:
            lines = list(session.execute(select(PurchaseLineRow).where(
                PurchaseLineRow.invoice_id == mv.ref_id, PurchaseLineRow.med_id == med_id)).scalars())
            if len(lines) != 1:
                continue
        line = lines[0]
        billed = line.ordered_qty + line.free_qty
        if line.taxable > 0 and billed > 0:
            per_pack, kind = line.taxable / billed, "taxable"
        elif line.rate > 0:
            per_pack, kind = float(line.rate), "rate"
        else:
            continue
        total_cost += per_pack * mv.packs
        total_packs += mv.packs
        basis.add(kind)
    if not total_packs:
        return {"costPerPack": None, "costBasis": "unknown"}
    return {"costPerPack": int(round(total_cost / total_packs)),
            "costBasis": "taxable" if basis == {"taxable"} else "rate"}


def _row(session: Session, product: ProductRow | None, moves: list[MovementRow]) -> dict:
    received = [m for m in moves if m.kind == RECEIVED]
    sold = -sum(m.qty for m in moves if m.kind == SOLD)
    adjusted = sum(m.qty for m in moves if m.kind == ADJUSTED)
    withdrawn = -sum(m.qty for m in moves if m.kind == WITHDRAWN)
    got = sum(m.qty for m in received)
    on_hand = got - sold + adjusted - withdrawn
    lots = sorted({m.batch_id for m in moves})
    lot_rows = session.execute(select(BatchLotRow).where(BatchLotRow.batch_id.in_(lots))).scalars().all() if lots else []
    held = int(session.execute(select(func.coalesce(func.sum(HoldingRow.qty), 0))
                               .where(HoldingRow.batch_id.in_(lots))).scalar() or 0) if lots else 0
    pack = max((m.pack_size for m in received), default=1) or 1
    first = moves[0]
    bills: dict[str, dict] = {}
    for m in received:
        b = bills.setdefault(m.ref_id or m.batch_id, {"invoiceId": m.ref_id, "distributor": m.party,
                                                      "invoiceNo": m.doc, "qty": 0, "packs": 0, "at": m.at,
                                                      "opening": not m.ref_id})
        b["qty"] += m.qty
        b["packs"] += m.packs
    opening = sum(m.qty for m in received if not m.ref_id)
    cost = _cost(session, received, first.product_id)
    return {
        "productId": first.product_id, "brand": product.brand if product else "", "batchKey": first.batch_key,
        "batchNo": first.batch_no, "packSize": pack,
        "exp": min((l.exp for l in lot_rows), default=""), "mrp": max((l.mrp for l in lot_rows), default=0),
        "received": got, "sold": sold, "adjusted": adjusted, "withdrawn": withdrawn, "onHand": on_hand,
        # stock that came in with no bill behind it (it was on the shelf before the shop began to keep bills here):
        # it is counted, and said to be opening stock, rather than passed off as something a bill supports
        "openingUnits": opening, "hasBill": opening < got,
        "strips": on_hand // pack if on_hand > 0 else 0, "looseUnits": on_hand % pack if on_hand > 0 else 0,
        "needsCount": on_hand < 0, "holdingOnHand": held, "agreesWithShelf": held == on_hand,
        "lots": lots, "bills": sorted(bills.values(), key=lambda b: b["at"]),
        "costPerPack": cost["costPerPack"], "costBasis": cost["costBasis"],
        "costPerUnit": (cost["costPerPack"] / pack) if cost["costPerPack"] is not None else None,
    }


def _grouped(session: Session, product_id: str | None) -> dict[tuple[str, str], list[MovementRow]]:
    stmt = select(MovementRow).order_by(MovementRow.id)
    if product_id:
        stmt = stmt.where(MovementRow.product_id == product_id)
    groups: dict[tuple[str, str], list[MovementRow]] = {}
    for m in session.execute(stmt).scalars():
        groups.setdefault((m.product_id, m.batch_key), []).append(m)
    return groups


class GetBatchLedgerQuery:
    """`ledger.getBatchLedger {productId?, onlyOnHand?, openingOnly?}` - one row per product and batch,
    pooled across distributors. ``openingOnly`` lists just the batches that hold stock no bill supports."""
    name = "ledger.getBatchLedger"

    def read(self, params: dict, session: Session) -> list[dict]:
        groups = _grouped(session, params.get("productId"))
        products = {p.product_id: p for p in session.execute(
            select(ProductRow).where(ProductRow.product_id.in_({k[0] for k in groups}))).scalars()} if groups else {}
        rows = [_row(session, products.get(pid), moves) for (pid, _), moves in groups.items()]
        if params.get("onlyOnHand"):
            rows = [r for r in rows if r["onHand"] != 0]
        if params.get("openingOnly"):
            rows = [r for r in rows if r["openingUnits"] > 0]
        return sorted(rows, key=lambda r: (r["brand"].lower(), r["exp"], r["batchKey"]))


class GetBatchEvidenceQuery:
    """`ledger.getBatchEvidence {productId, batchNo}` - the row plus every bill line, sale and
    adjustment behind it, so the arithmetic can be checked by eye."""
    name = "ledger.getBatchEvidence"

    def read(self, params: dict, session: Session) -> dict | None:
        key = batch_key(params.get("batchNo", ""))
        moves = _grouped(session, params["productId"]).get((params["productId"], key))
        if not moves:
            return None
        product = session.get(ProductRow, params["productId"])
        invoices = {m.ref_id for m in moves if m.kind == RECEIVED and m.ref_id}
        purchases = session.execute(select(PurchaseLineRow).where(
            PurchaseLineRow.batch_key == key, PurchaseLineRow.invoice_id.in_(invoices or [""]))).scalars().all()

        def view(m: MovementRow) -> dict:
            return {"at": m.at, "qty": m.qty, "refId": m.ref_id, "doc": m.doc, "party": m.party,
                    "price": m.price, "note": m.note, "batchId": m.batch_id}

        return {
            **_row(session, product, moves),
            "purchases": [{"invoiceId": l.invoice_id, "distributor": l.distributor, "invoiceNo": l.invoice_no,
                           "date": l.invoice_date, "packs": l.ordered_qty, "freePacks": l.free_qty, "rate": l.rate,
                           "mrp": l.mrp, "taxable": l.taxable, "gstBps": l.gst_bps, "hsn": l.hsn,
                           "productCode": l.product_code} for l in purchases],
            "sales": [view(m) for m in moves if m.kind == SOLD],
            "adjustments": [view(m) for m in moves if m.kind in (ADJUSTED, WITHDRAWN)],
        }


class ResolveProductCodeQuery:
    """`ledger.resolveProductCode {distributor, code}` - the product a distributor's own item
    code stands for, learned from bill lines a person has already checked. Never from lines
    nobody confirmed, so a wrong name match cannot teach itself. None when not yet learned,
    or when the code has pointed at different products (then a person decides again)."""
    name = "ledger.resolveProductCode"

    def read(self, params: dict, session: Session) -> dict | None:
        code = (params.get("code") or "").strip()
        key = party_key(params.get("distributor", ""))
        if not code or not key:
            return None
        rows = session.execute(
            select(PurchaseLineRow.med_id, func.count()).where(
                PurchaseLineRow.party_key == key, PurchaseLineRow.product_code == code,
                PurchaseLineRow.verified.is_(True), PurchaseLineRow.med_id != "").group_by(PurchaseLineRow.med_id)).all()
        if len(rows) != 1:
            return None
        return {"productId": rows[0][0], "seen": int(rows[0][1])}


class GetOfferHistoryQuery:
    """`ledger.getOfferHistory {productId?, distributor?}` - what each distributor charged for
    each product, bill by bill: listed rate, MRP, free packs and the net cost per pack after
    scheme and cash discount. Built from the bills themselves, so it grows with use and is the
    basis for comparing distributors when ordering."""
    name = "ledger.getOfferHistory"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(PurchaseLineRow).where(PurchaseLineRow.med_id != "")
        if params.get("productId"):
            stmt = stmt.where(PurchaseLineRow.med_id == params["productId"])
        if params.get("distributor"):
            stmt = stmt.where(PurchaseLineRow.party_key == party_key(params["distributor"]))
        groups: dict[tuple[str, str], list[PurchaseLineRow]] = {}
        for line in session.execute(stmt.order_by(PurchaseLineRow.invoice_date.desc(), PurchaseLineRow.line_id)).scalars():
            groups.setdefault((line.party_key, line.med_id), []).append(line)
        brands = {p.product_id: p.brand for p in session.execute(
            select(ProductRow).where(ProductRow.product_id.in_({k[1] for k in groups}))).scalars()} if groups else {}
        out = []
        for (_, med_id), lines in groups.items():
            entries = []
            for l in lines:
                billed = l.ordered_qty + l.free_qty
                net = round(l.taxable / billed) if l.taxable > 0 and billed > 0 else None
                entries.append({
                    "date": l.invoice_date, "invoiceNo": l.invoice_no, "packs": l.ordered_qty, "freePacks": l.free_qty,
                    "rate": l.rate, "mrp": l.mrp, "netPerPack": net,
                    "discountBps": round((1 - net / l.rate) * 10000) if net is not None and l.rate > 0 else None,
                })
            out.append({"distributor": lines[0].distributor, "productId": med_id, "brand": brands.get(med_id, ""),
                        "productCode": next((l.product_code for l in lines if l.product_code), ""),
                        "latest": entries[0], "entries": entries})
        return sorted(out, key=lambda r: (r["brand"].lower(), r["distributor"].lower()))


class GetUnmatchedNamesQuery:
    """`ledger.getUnmatchedNames` - names seen on bills and customers' orders that match no catalogue product and
    have not been settled yet, each with a draft product and the existing products it looks like. These are the
    candidates for growing the catalogue from real purchases; a person confirms each one (`catalogue.confirmName`)."""
    name = "ledger.getUnmatchedNames"

    def read(self, params: dict, session: Session) -> list[dict]:
        from .catalogue import names_to_confirm

        return names_to_confirm(session)


class GetSaleReturnEvidenceQuery:
    """`ledger.getSaleReturnEvidence {billNo? | saleId?, medId?, batchNo?, customerId?}` - what the shop's
    own records say about something a customer brings back. Evidence only: whether it is on our
    bill, whether that batch was ever received here and from whom, and what this customer bought
    before. The pharmacist decides."""
    name = "ledger.getSaleReturnEvidence"

    def read(self, params: dict, session: Session) -> dict:
        from ..billing.projectors import SaleRow

        sold = MovementRow.kind == SOLD
        sale_id = params.get("saleId", "")
        bill = None
        if params.get("billNo") or sale_id:
            stmt = select(MovementRow).where(sold)
            stmt = stmt.where(MovementRow.doc == params["billNo"]) if params.get("billNo") else stmt.where(MovementRow.ref_id == sale_id)
            lines = session.execute(stmt.order_by(MovementRow.id)).scalars().all()
            if lines:
                sale_id = lines[0].ref_id
                sale = session.get(SaleRow, sale_id)
                products = {p.product_id: p.brand for p in session.execute(
                    select(ProductRow).where(ProductRow.product_id.in_({l.product_id for l in lines}))).scalars()}
                bill = {"billNo": lines[0].doc, "saleId": sale_id, "at": lines[0].at,
                        "customerId": sale.customer_id if sale else None,
                        "lines": [{"productId": l.product_id, "brand": products.get(l.product_id, ""),
                                   "batchNo": l.batch_no, "qty": -l.qty, "price": l.price} for l in lines]}
        customer = params.get("customerId") or (bill or {}).get("customerId")
        key = batch_key(params.get("batchNo", ""))
        med_id = params.get("medId", "")
        item = None
        if med_id:
            product = session.get(ProductRow, med_id)
            item = {"productId": med_id, "brand": product.brand if product else "", "batchNo": params.get("batchNo", "")}

        evidence: dict = {"onThisBill": None, "batchEverReceived": None, "receivedFrom": [], "receivedQty": 0,
                          "soldQty": 0, "customerBoughtBefore": []}
        if bill and med_id:
            evidence["onThisBill"] = any(l["productId"] == med_id and (not key or batch_key(l["batchNo"]) == key)
                                         for l in bill["lines"])
        if med_id and key:
            moves = session.execute(select(MovementRow).where(
                MovementRow.product_id == med_id, MovementRow.batch_key == key)).scalars().all()
            got = [m for m in moves if m.kind == RECEIVED]
            evidence["batchEverReceived"] = bool(got)
            evidence["receivedFrom"] = sorted({m.party for m in got if m.party})
            evidence["receivedQty"] = sum(m.qty for m in got)
            evidence["soldQty"] = -sum(m.qty for m in moves if m.kind == SOLD)
        if customer and med_id:
            rows = session.execute(
                select(MovementRow, SaleRow).join(SaleRow, SaleRow.sale_id == MovementRow.ref_id)
                .where(sold, MovementRow.product_id == med_id, SaleRow.customer_id == customer)
                .order_by(MovementRow.id.desc()).limit(20)).all()
            evidence["customerBoughtBefore"] = [{"billNo": m.doc, "at": m.at, "batchNo": m.batch_no, "qty": -m.qty}
                                                for m, _ in rows]
        return {"bill": bill, "item": item, "customerId": customer, "evidence": evidence}


class GetLotSalesQuery:
    """`ledger.getLotSales {batchId}` - what was sold from one lot, by sale line, net of any re-pointing.
    This is what has to be corrected if the lot turns out to be a different batch."""
    name = "ledger.getLotSales"

    def read(self, params: dict, session: Session) -> list[dict]:
        net: dict[tuple[str, str], dict] = {}
        for m in session.execute(select(MovementRow).where(
                MovementRow.batch_id == params["batchId"], MovementRow.kind == SOLD).order_by(MovementRow.id)).scalars():
            row = net.setdefault((m.ref_id, m.line_id), {"saleId": m.ref_id, "lineId": m.line_id, "billNo": m.doc, "qty": 0})
            row["qty"] -= m.qty
        return [r for r in net.values() if r["qty"] > 0]


class GetProvisionalQuery:
    """`ledger.getProvisional` - stock on sale from bill lines that have not been checked against the goods,
    what has been sold from it, and anything that makes it worth a look. The list the pharmacist reviews
    (``reviewDue`` once everything else is checked)."""
    name = "ledger.getProvisional"

    def read(self, params: dict, session: Session) -> dict:
        from ..receiving.projectors import (DiscrepancyRow, InvoiceLineRow, InvoiceRow, ReceiptRow, outcomes_for)

        lots = session.execute(select(BatchLotRow).where(BatchLotRow.provisional.is_(True))
                               .order_by(BatchLotRow.exp, BatchLotRow.batch_no)).scalars().all()
        brands = {p.product_id: p.brand for p in session.execute(
            select(ProductRow).where(ProductRow.product_id.in_({l.product_id for l in lots}))).scalars()} if lots else {}
        out = []
        for lot in lots:
            invoice = session.get(InvoiceRow, lot.source_invoice_id) if lot.source_invoice_id else None
            holding = session.get(HoldingRow, lot.batch_id)
            moves = session.execute(select(MovementRow).where(MovementRow.batch_id == lot.batch_id)).scalars().all()
            line = session.execute(select(InvoiceLineRow).where(InvoiceLineRow.line_id == lot.source_line_id)).scalars().first()
            concern = ""
            if line is not None and line.verified and line.received_qty == 0:
                concern = "not_received"
            receipt = session.execute(select(ReceiptRow).where(ReceiptRow.invoice_id == lot.source_invoice_id)).scalars().first()
            if receipt is not None:
                found = list(session.execute(select(DiscrepancyRow).where(
                    DiscrepancyRow.receipt_id == receipt.receipt_id, DiscrepancyRow.line_id == lot.source_line_id)).scalars())
                decided = outcomes_for(session, [d.discrepancy_id for d in found])
                held = [o.outcome for o in decided.values() if o.outcome in ("return", "hold")]
                concern = held[0] + ("ed" if held[0] == "return" else "") if held else concern
            sold = -sum(m.qty for m in moves if m.kind == SOLD)
            out.append({
                "batchId": lot.batch_id, "lineId": lot.source_line_id, "productId": lot.product_id, "brand": brands.get(lot.product_id, ""),
                "batchNo": lot.batch_no, "exp": lot.exp, "mrp": lot.mrp,
                "invoiceId": lot.source_invoice_id or "", "invoiceNo": invoice.invoice_no if invoice else "",
                "distributor": invoice.distributor if invoice else "", "date": invoice.date if invoice else "",
                "billedUnits": sum(m.qty for m in moves if m.kind == RECEIVED), "soldUnits": sold,
                "onHand": holding.qty if holding else 0, "lineChecked": bool(line.verified) if line else False,
                "concern": concern,            # "" | not_received | returned | hold
            })
        open_invoices = {i.invoice_id for i in session.execute(
            select(InvoiceRow).where(InvoiceRow.status != "accepted")).scalars()}
        provisional_invoices = {l["invoiceId"] for l in out}
        return {"lots": out, "count": len(out), "soldUnits": sum(l["soldUnits"] for l in out),
                "reviewDue": bool(out) and not (open_invoices - provisional_invoices)}


class GetSalesAtRiskQuery:
    """`ledger.getSalesAtRisk` - sales already made from goods whose bill line the pharmacist has decided to
    Return or Hold (D3, task 5.5). Checked or not, provisional or not. It only shows; nothing is changed or
    undone, because what to do about a customer who already has the medicine is the pharmacist's call."""
    name = "ledger.getSalesAtRisk"

    def read(self, params: dict, session: Session) -> dict:
        from ..receiving.projectors import DiscrepancyRow, InvoiceLineRow, InvoiceRow, ReceiptRow, outcomes_for

        found = session.execute(select(DiscrepancyRow, ReceiptRow, InvoiceLineRow)
                                .join(ReceiptRow, ReceiptRow.receipt_id == DiscrepancyRow.receipt_id)
                                .join(InvoiceLineRow, InvoiceLineRow.line_id == DiscrepancyRow.line_id)).all()
        outcomes = outcomes_for(session, [d.discrepancy_id for d, _, _ in found])
        out: list[dict] = []
        seen: set[tuple[str, str]] = set()
        for discrepancy, receipt, line in found:
            outcome = outcomes.get(discrepancy.discrepancy_id)
            if outcome is None or outcome.outcome not in ("return", "hold"):
                continue
            invoice = session.get(InvoiceRow, receipt.invoice_id)
            lots = session.execute(select(BatchLotRow).where(
                BatchLotRow.source_invoice_id == line.invoice_id, BatchLotRow.product_id == line.med_id)).scalars().all()
            for lot in lots:
                if lot.source_line_id != line.line_id and batch_key(lot.batch_no) != batch_key(line.batch_no):
                    continue
                key = (lot.batch_id, discrepancy.discrepancy_id)
                sales = GetLotSalesQuery().read({"batchId": lot.batch_id}, session)
                if key in seen or not sales:
                    continue
                seen.add(key)
                out.append({
                    "batchId": lot.batch_id, "productId": lot.product_id, "batchNo": lot.batch_no,
                    "invoiceNo": invoice.invoice_no if invoice else "", "distributor": invoice.distributor if invoice else "",
                    "discrepancyId": discrepancy.discrepancy_id, "kind": discrepancy.kind, "outcome": outcome.outcome,
                    "soldUnits": sum(s["qty"] for s in sales), "sales": sales,
                })
        return {"count": len(out), "lots": out}


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001, ARG001
    for q in (GetBatchLedgerQuery(), GetBatchEvidenceQuery(), ResolveProductCodeQuery(), GetOfferHistoryQuery(),
              GetUnmatchedNamesQuery(), GetSaleReturnEvidenceQuery(), GetLotSalesQuery(), GetProvisionalQuery(),
              GetSalesAtRiskQuery()):
        query_bus.register(q)
    from .catalogue import AliasProjector, BindWaitingHandler, ConfirmNameHandler, GetNameVariantsQuery, ResolveNameQuery

    command_bus.register(ConfirmNameHandler())
    command_bus.register(BindWaitingHandler())
    query_bus.register(ResolveNameQuery())
    query_bus.register(GetNameVariantsQuery())
    projections.register(LedgerProjector())
    projections.register(AliasProjector())
