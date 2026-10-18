"""Inventory handlers: the `catalogueProduct` command and the read queries the
Counter needs — `findSaleableBatch` (FEFO, INV-9), `getBatch`, `getProduct`."""
from __future__ import annotations

import json
from difflib import SequenceMatcher

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m1 import BatchRef, CatalogueProductInput, ProductView
from ...contracts.m2 import AdjustInput, LabelInput, PlaceInput
from ...contracts.m3 import ExpiringBatchView, MarkBatchInput
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.event_store import EventStore, NewEvent
from ...kernel.names import batch_key
from .identity import brand_root, canonical_key, display_name, pack_known, pack_size, rank, strips_per_box
from .projectors import BatchLotRow, HoldingRow, ProductRow

# Default "order when at or below this" level (in base units / tablets),
# until per-medicine levels exist.
_LOW_STOCK_LEVEL = 30

# Character-level tolerance for a brand read off a strip by camera. Only used for
# strip identification: a bill's text is typed or printed cleanly, but OCR on foil
# turns l into I and 5 into S, which no word-level scorer can forgive.
_FUZZY_ACCEPT = 0.74
_FUZZY_MARGIN = 0.10


class CatalogueProductHandler:
    name = "inventory.catalogueProduct"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        try:
            data = CatalogueProductInput(**(payload or {}))
        except Exception as exc:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "product.identity", str(exc)) from exc
        # One canonical identity per medicine: if the same medicine is already
        # catalogued (regardless of how strength/units are spelt), reuse it rather
        # than minting a second productId -- the "Crocin 650" == "Crocin 650mg"
        # rule, enforced at the source so a purchase can never fork a SKU.
        key = canonical_key(data.brand, data.strength, data.form)
        existing = ctx.session.execute(
            select(ProductRow).where(ProductRow.canonical_key == key)
        ).scalars().first()
        if existing is not None:
            return HandlerResult(events=[], result={"productId": existing.product_id, "reused": True})
        pid = data.productId or ctx.idgen.uuid7()
        if ctx.session.get(ProductRow, pid) is not None:
            return HandlerResult(events=[], result={"productId": pid, "reused": True})
        event = NewEvent("product", pid, "ProductCatalogued", {
            "productId": pid, "brand": display_name(data.brand, data.strength), "molecule": data.molecule,
            "strength": data.strength, "form": data.form, "pack": data.pack,
            "schedule": data.schedule, "canonicalKey": key, "packSize": pack_size(data.form, data.pack),
        })
        return HandlerResult(events=[event], result={"productId": pid})


class ResolveProductQuery:
    """`inventory.resolveProduct` -- given a raw medicine name as printed on a
    distributor bill, return the catalogued product it refers to, tolerating
    unit/spelling differences ("Crocin 650mg" -> our "Crocin 650"). Deterministic
    and explainable; an AI resolver can slot in behind it. Returns the confident
    best match plus the ranked shortlist so Receiving can SHOW what a line bound
    to (never a silent rewrite)."""
    name = "inventory.resolveProduct"

    def read(self, params: dict, session: Session) -> dict:
        name = (params.get("name") or params.get("brand") or "").strip()
        threshold = float(params.get("threshold") or 0.9)
        if not name:
            return {"query": name, "best": None, "ambiguous": False, "candidates": []}
        products = list(session.execute(select(ProductRow)).scalars())
        ranked = rank(name, products)
        # collapse true-duplicates so they don't masquerade as ambiguity
        seen: set[str] = set()
        uniq = []
        for c in ranked:
            k = canonical_key(c.brand, c.strength, c.form)
            if k in seen:
                continue
            seen.add(k)
            uniq.append(c)

        def _d(c) -> dict:  # noqa: ANN001
            return {"productId": c.productId, "brand": c.brand, "molecule": c.molecule,
                    "strength": c.strength, "form": c.form, "score": round(c.score, 3), "reason": c.reason}

        best = uniq[0] if uniq else None
        ambiguous = bool(best and len(uniq) >= 2 and uniq[1].score >= best.score - 1e-9)
        confident = best is not None and best.score >= threshold and not ambiguous
        return {
            "query": name,
            "best": _d(best) if confident else None,
            "ambiguous": ambiguous,
            "candidates": [_d(c) for c in uniq[:5]],
        }


class PlaceHandler:
    name = "inventory.place"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = PlaceInput(**payload)
        if ctx.query("inventory.getBatch", {"id": data.batchId}) is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "batch", "no such batch")
        # Placing on a shelf makes the lot saleable to the Counter (WF-16, FEFO).
        return HandlerResult(events=[
            NewEvent("batchlot", data.batchId, "BatchPlaced",
                     {"batchId": data.batchId, "locationId": data.locationId}),
            NewEvent("batchlot", data.batchId, "BatchMarkedSaleable",
                     {"batchId": data.batchId, "locationId": data.locationId}),
        ], result={"ok": True})


class LabelHandler:
    name = "inventory.label"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = LabelInput(**payload)
        if ctx.query("inventory.getBatch", {"id": data.batchId}) is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "batch", "no such batch")
        barcode = data.barcode or f"BC-{data.batchId[:8]}"
        return HandlerResult(events=[
            NewEvent("batchlot", data.batchId, "BatchLabelled",
                     {"batchId": data.batchId, "barcode": barcode}),
        ], result={"barcode": barcode})


class AdjustHandler:
    name = "inventory.adjust"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = AdjustInput(**payload)
        batch = ctx.query("inventory.getBatch", {"id": data.batchId})
        if batch is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "batch", "no such batch")
        if batch["qty"] + data.delta < 0:
            raise DomainRejection(ErrorCode.INVALID_AMOUNT, "inventory.adjust",
                                  "adjustment would make quantity negative")
        return HandlerResult(events=[
            NewEvent("batchlot", data.batchId, "InventoryAdjusted",
                     {"batchId": data.batchId, "delta": data.delta, "reason": data.reason}),
        ], result={"ok": True})


class MarkShortDatedHandler:
    name = "inventory.markShortDated"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = MarkBatchInput(**payload)
        return HandlerResult(events=[
            NewEvent("batchlot", data.batchId, "BatchShortDated", {"batchId": data.batchId}),
        ], result={"ok": True})


class MarkExpiredHandler:
    name = "inventory.markExpired"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = MarkBatchInput(**payload)
        return HandlerResult(events=[
            NewEvent("batchlot", data.batchId, "BatchExpired", {"batchId": data.batchId}),
        ], result={"ok": True})


def _purchase_cost(session: Session, batch: BatchLotRow) -> dict:
    unknown = {"purchaseRate": 0, "purchaseRateKnown": False,
               "purchaseGstBps": None, "effectivePurchaseCost": None}
    if not batch.source_invoice_id:
        return unknown
    from ..receiving.aggregate import fold_invoice
    from ..receiving.projectors import InvoiceLineRow

    rows = session.execute(
        select(InvoiceLineRow)
        .where(
            InvoiceLineRow.invoice_id == batch.source_invoice_id,
            InvoiceLineRow.med_id == batch.product_id,
        )
    ).scalars().all()
    matching = [row for row in rows if row.batch_no == batch.batch_no or any(
        item.get("batchNo") == batch.batch_no for item in json.loads(row.batches_json or "[]")
    )]
    if len(matching) != 1 or matching[0].rate <= 0:
        return unknown
    row = matching[0]
    invoice = fold_invoice(EventStore.stream(session, "invoice", batch.source_invoice_id))
    source = invoice.lines.get(row.line_id)
    gst = source.gstRateBps if source else None
    rate = int(row.rate)
    return {"purchaseRate": rate, "purchaseRateKnown": True, "purchaseGstBps": gst,
            "effectivePurchaseCost": rate + (rate * gst + 5000) // 10000 if gst is not None else None}


def _batch_ref(session: Session, batch: BatchLotRow, holding: HoldingRow | None) -> dict:
    qty = holding.qty if holding else 0
    return BatchRef(
        batchId=batch.batch_id, productId=batch.product_id, batchNo=batch.batch_no,
        exp=batch.exp, mrp=batch.mrp, **_purchase_cost(session, batch),
        qty=qty, status=batch.status,
        mfg=batch.mfg, sourceInvoiceId=batch.source_invoice_id,
        locationId=(holding.location_id if holding else None),
        needsCount=qty < 0, provisional=bool(batch.provisional),
    ).model_dump()


class FindSaleableBatchQuery:
    name = "inventory.findSaleableBatch"

    def read(self, params: dict, session: Session) -> dict | None:
        med_id = params["medId"]
        row = session.execute(
            select(BatchLotRow, HoldingRow)
            .join(HoldingRow, HoldingRow.batch_id == BatchLotRow.batch_id)
            .where(
                BatchLotRow.product_id == med_id,
                BatchLotRow.status.in_(("saleable", "short_dated")),
                HoldingRow.saleable.is_(True),
                HoldingRow.qty > 0,
            )
            .order_by(BatchLotRow.exp)  # FEFO: earliest expiry first (INV-9)
        ).first()
        if row is None:
            return None
        batch, holding = row
        return _batch_ref(session, batch, holding)


class GetBatchQuery:
    name = "inventory.getBatch"

    def read(self, params: dict, session: Session) -> dict | None:
        batch = session.get(BatchLotRow, params["id"])
        if batch is None:
            return None
        holding = session.get(HoldingRow, params["id"])
        return _batch_ref(session, batch, holding)


class GetProductBatchesQuery:
    """`inventory.getProductBatches` — every batch of one medicine that is on the
    shelf right now.

    This is the candidate set for reading a strip at the counter. Knowing the
    medicine first turns identification into a choice between the two or three
    batches of that product actually held, instead of a search across every batch
    in the shop, which is what lets a poor read still land on the right batch.
    """

    name = "inventory.getProductBatches"

    def read(self, params: dict, session: Session) -> list[dict]:
        # includeEmpty: also the batches whose record shows none left. A strip may be in the
        # pharmacist's hand whose batch the record thinks is finished; the sale is allowed and the
        # batch is flagged for a count (nothing is enforced at the counter).
        stmt = (
            select(BatchLotRow, HoldingRow)
            .join(HoldingRow, HoldingRow.batch_id == BatchLotRow.batch_id)
            .where(
                BatchLotRow.product_id == params["medId"],
                BatchLotRow.status.in_(("saleable", "short_dated")),
                HoldingRow.saleable.is_(True),
            )
            .order_by(BatchLotRow.exp)
        )
        if not params.get("includeEmpty"):
            stmt = stmt.where(HoldingRow.qty > 0)
        rows = [
            {
                "batchId": batch.batch_id, "batchNo": batch.batch_no, "exp": batch.exp,
                "mrp": batch.mrp, "qty": holding.qty, "status": batch.status, "empty": holding.qty <= 0,
                "provisional": bool(batch.provisional),
            }
            for batch, holding in session.execute(stmt).all()
        ]
        _with_reservations(session, rows)
        return merge_lots(rows) if params.get("merge") else rows


def _with_reservations(session: Session, rows: list[dict]) -> None:
    """Note on each batch what is set aside in it for customers waiting for their order (task 7.2).
    A note only: the counter can still sell from the batch."""
    from ..procurement import reservations

    held = reservations(session, [r["batchId"] for r in rows])
    for row in rows:
        r = held.get(row["batchId"])
        row["reservedUnits"] = r["units"] if r else 0
        row["reservedFor"] = list(r["for"]) if r else []


def merge_lots(rows: list[dict]) -> list[dict]:
    """The same batch number received on several bills is several stock lots but one batch to the person
    at the counter. Each group becomes one row: its quantity is the sum, its exp the earliest, and its
    ``batchId`` the earliest-expiring lot (the one drawn from first); ``lots`` lists them all."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(batch_key(row["batchNo"]) or row["batchId"], []).append(row)
    merged = []
    for lots in groups.values():
        lots = sorted(lots, key=lambda l: (l["exp"], l["batchId"]))
        first = lots[0]
        merged.append({**first, "qty": sum(l["qty"] for l in lots), "empty": all(l["empty"] for l in lots),
                       "provisional": any(l["provisional"] for l in lots),
                       "reservedUnits": sum(l.get("reservedUnits", 0) for l in lots),
                       "reservedFor": [n for l in lots for n in l.get("reservedFor", [])],
                       "lots": [{"batchId": l["batchId"], "qty": l["qty"], "exp": l["exp"], "provisional": l["provisional"]}
                                for l in lots]})
    return sorted(merged, key=lambda m: (m["exp"], m["batchNo"]))


class AllocateBatchQuery:
    """`inventory.allocateBatch {batchId, qty}` - which lots a quantity of one batch comes from. When the same
    batch number sits in several lots, the quantity is drawn from the earliest-expiring lot first and spills
    into the next. ``short`` is whatever the lots together cannot cover (in base units); nothing is refused -
    the counter decides what to do about it (plan D4)."""
    name = "inventory.allocateBatch"

    def read(self, params: dict, session: Session) -> dict | None:
        picked = session.get(BatchLotRow, params["batchId"])
        if picked is None:
            return None
        want = int(params["qty"])
        key = batch_key(picked.batch_no)
        rows = session.execute(
            select(BatchLotRow, HoldingRow).join(HoldingRow, HoldingRow.batch_id == BatchLotRow.batch_id)
            .where(BatchLotRow.product_id == picked.product_id, BatchLotRow.status.in_(("saleable", "short_dated")),
                   HoldingRow.saleable.is_(True)).order_by(BatchLotRow.exp, BatchLotRow.batch_id)
        ).all()
        siblings = [(b, h) for b, h in rows if batch_key(b.batch_no) == key]
        parts, left = [], want
        for lot, holding in siblings:
            take = min(left, max(holding.qty, 0))
            if take > 0:
                parts.append({"batchId": lot.batch_id, "qty": take, "provisional": bool(lot.provisional)})
                left -= take
        if not parts:                      # nothing held: the sale is still allowed, against the lot that was picked
            parts = [{"batchId": picked.batch_id, "qty": want, "provisional": bool(picked.provisional)}]
            left = want
        return {"parts": parts, "short": left, "batchNo": picked.batch_no}


class GetExpiringQuery:
    name = "inventory.getExpiring"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(
            select(BatchLotRow, HoldingRow)
            .join(HoldingRow, HoldingRow.batch_id == BatchLotRow.batch_id)
            .where(BatchLotRow.status.in_(("saleable", "short_dated", "expired")))
            .order_by(BatchLotRow.exp)
        ).all()
        return [
            ExpiringBatchView(
                batchId=batch.batch_id, productId=batch.product_id, batchNo=batch.batch_no,
                exp=batch.exp, qty=holding.qty, status=batch.status,
            ).model_dump()
            for batch, holding in rows
        ]


class IdentifyFromTextQuery:
    """`inventory.identifyFromText` — which catalogued medicine this printed text is.

    The brand on a strip is printed several times larger than the batch overprint,
    so it is the most reliable thing on the pack by a wide margin. OCR returns the
    whole face of the strip as a jumble of lines — brand, salt, dosage, storage,
    maker — and nothing says which line is the name. So every line is scored
    against the master and the best one wins: the brand stands out because it is
    the only line that matches a medicine this shop actually carries.
    """

    name = "inventory.identifyFromText"

    def read(self, params: dict, session: Session) -> dict:
        from .identity import scan_identity_matches

        lines = [str(t).strip() for t in (params.get("lines") or []) if str(t).strip()]
        threshold = float(params.get("threshold") or 0.75)
        empty = {"productId": "", "brand": "", "score": 0.0, "runnerUp": 0.0,
                 "matchedText": "", "confident": False, "exact": False, "candidates": []}
        if not lines:
            return empty
        products = list(session.execute(select(ProductRow)).scalars())
        if not products:
            return empty

        matches = {}
        for line in lines:
            if len(line) < 3:
                continue
            for candidate in rank(line, products):
                previous = matches.get(candidate.productId)
                if previous is None or candidate.score > previous[0].score:
                    matches[candidate.productId] = candidate, line

        ranked = sorted(matches.values(), key=lambda pair: (-pair[0].score, pair[0].productId))
        if ranked and ranked[0][0].score >= threshold:
            match, matched_text = ranked[0]
            runner_up = ranked[1][0].score if len(ranked) > 1 else 0.0
            exact = scan_identity_matches(matched_text, match.brand, match.strength, match.form)
            return {
                "productId": match.productId,
                "brand": match.brand,
                "score": round(match.score, 3),
                "runnerUp": round(runner_up, 3),
                "matchedText": matched_text,
                "confident": exact and match.score - runner_up >= _FUZZY_MARGIN,
                "exact": exact,
                "candidates": [{"productId": candidate.productId, "brand": candidate.brand,
                                "score": round(candidate.score, 3)} for candidate, _ in ranked[:4]],
            }
        return self._by_characters(lines, products) or empty

    def _by_characters(self, lines: list[str], products) -> dict | None:  # noqa: ANN001
        """Second pass for a brand the camera mangled.

        Same shape of judgement the batch matcher makes: score against the closed
        set of medicines this shop carries, accept only a clear winner, and refuse
        rather than guess when two brands read alike.
        """
        roots = [(p, brand_root(p.brand)) for p in products]
        best_score, second_score, winner, source = 0.0, 0.0, None, ""
        for line in lines:
            root = brand_root(line)
            if len(root) < 4:
                continue
            for product, product_root in roots:
                if not product_root:
                    continue
                score = SequenceMatcher(None, root, product_root).ratio()
                if score > best_score:
                    best_score, second_score, winner, source = score, best_score, product, line
                elif score > second_score and product is not winner:
                    second_score = score
        if winner is None or best_score < _FUZZY_ACCEPT or best_score - second_score < _FUZZY_MARGIN:
            return None
        return {
            "productId": winner.product_id,
            "brand": winner.brand,
            "score": round(best_score, 3),
            "runnerUp": round(second_score, 3),
            "matchedText": source,
            "confident": False,
            "exact": False,
            "candidates": [{"productId": winner.product_id, "brand": winner.brand, "score": round(best_score, 3)}],
        }


class GetProductQuery:
    name = "inventory.getProduct"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(ProductRow, params["id"])
        if row is None:
            return None
        return ProductView(
            productId=row.product_id, brand=row.brand, molecule=row.molecule,
            strength=row.strength, form=row.form, schedule=row.schedule, packSize=row.pack_size,
            stripsPerBox=strips_per_box(row.form, row.pack), packKnown=pack_known(row.form, row.pack),
        ).model_dump()


class GetRunningLowQuery:
    """`inventory.getRunningLow` — the reorder signal (Ch19/20): medicines the shop
    carries whose saleable on-hand has run out (finished) or dropped to/under the
    reorder level (low). Only products with a real stocking history are counted —
    a catalogued-but-never-bought item is not "running out"."""
    name = "inventory.getRunningLow"

    def read(self, params: dict, session: Session) -> dict:
        level = int(params.get("level") or _LOW_STOCK_LEVEL)
        carried = [pid for (pid,) in session.execute(select(BatchLotRow.product_id).distinct()).all()]
        if not carried:
            return {"level": level, "finished": 0, "low": 0, "count": 0, "rows": []}
        on_hand = {
            pid: int(qty or 0)
            for pid, qty in session.execute(
                select(BatchLotRow.product_id, func.coalesce(func.sum(HoldingRow.qty), 0))
                .join(HoldingRow, HoldingRow.batch_id == BatchLotRow.batch_id)
                .where(BatchLotRow.status.in_(("saleable", "short_dated")), HoldingRow.saleable.is_(True))
                .group_by(BatchLotRow.product_id)
            ).all()
        }
        brands = {p.product_id: p.brand for p in session.execute(select(ProductRow)).scalars()}
        rows, finished, low = [], 0, 0
        for pid in carried:
            qty = on_hand.get(pid, 0)
            if qty <= 0:
                finished += 1
                rows.append({"productId": pid, "brand": brands.get(pid, pid), "onHand": 0})
            elif qty <= level:
                low += 1
                rows.append({"productId": pid, "brand": brands.get(pid, pid), "onHand": qty})
        rows.sort(key=lambda r: r["onHand"])   # finished first, then the lowest
        return {"level": level, "finished": finished, "low": low, "count": finished + low, "rows": rows}


class ListProductsQuery:
    """`inventory.listProducts` — the product master plus current saleable on-hand
    for every catalogued medicine, in one call (name, molecule, pack, and stock).
    The reorder/velocity signals for Buying are joined against this."""
    name = "inventory.listProducts"

    def read(self, params: dict, session: Session) -> list[dict]:
        on_hand = {
            pid: int(qty or 0)
            for pid, qty in session.execute(
                select(BatchLotRow.product_id, func.coalesce(func.sum(HoldingRow.qty), 0))
                .join(HoldingRow, HoldingRow.batch_id == BatchLotRow.batch_id)
                .where(BatchLotRow.status.in_(("saleable", "short_dated")), HoldingRow.saleable.is_(True))
                .group_by(BatchLotRow.product_id)
            ).all()
        }
        return [
            {
                "productId": p.product_id, "brand": p.brand, "molecule": p.molecule,
                "strength": p.strength, "form": p.form, "schedule": p.schedule,
                "packSize": p.pack_size, "onHand": on_hand.get(p.product_id, 0),
            }
            for p in session.execute(select(ProductRow)).scalars()
        ]


class GetCountFlagsQuery:
    """`inventory.getCountFlags` — batches whose record went below zero.

    That happens when two counters sell the last strip at the same moment: both
    sales stand (the strips were handed over), so the record is short of reality
    and the shelf has to be counted. Newest-looking first is not meaningful here;
    the most-negative batch is listed first because it is the furthest off."""

    name = "inventory.getCountFlags"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(
            select(BatchLotRow, HoldingRow, ProductRow.brand)
            .join(HoldingRow, HoldingRow.batch_id == BatchLotRow.batch_id)
            .outerjoin(ProductRow, ProductRow.product_id == BatchLotRow.product_id)
            .where(HoldingRow.qty < 0)
            .order_by(HoldingRow.qty, BatchLotRow.batch_id)
        ).all()
        return [
            {
                "batchId": batch.batch_id, "productId": batch.product_id, "brand": brand or batch.product_id,
                "batchNo": batch.batch_no, "qty": holding.qty, "locationId": holding.location_id,
            }
            for batch, holding, brand in rows
        ]
