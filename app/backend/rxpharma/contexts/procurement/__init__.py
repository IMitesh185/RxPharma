"""Distributor & Procurement (E06/E07/E02, Module 05) — decide what to buy, from
whom, and whether a deal is real. A Purchase Order runs Draft -> Placed and is
closed when Receiving accepts the goods. A **Scheme** is evaluated on landed cost
vs **expiry risk**: a short-dated "bait" offer is recommended for decline (CON-5).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import Boolean, Integer, String, Text, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.envelopes import Query
from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.buying import (
    CustomerOrderCloseInput,
    CustomerOrderInput,
    CustomerOrderView,
    PlaceOrderInput,
    PlacedLine,
    PlacedOrder,
    RecommendationFeedbackInput,
    SupplierOption,
    SuppliersView,
    ToOrderRow,
    ToOrderView,
)
from ...contracts.m5 import (
    DistributorAccountView,
    DistributorBillView,
    DistributorDirectoryRow,
    DistributorDirectoryView,
    DistributorUpsertInput,
    OrderComposeInput,
    OrderLineView,
    OrderPlaceInput,
    PurchaseOrderView,
    SchemeAcceptInput,
    SchemeDeclineInput,
    SchemeEvaluateInput,
    SchemeView,
)
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent
from ...kernel.names import party_key

_PO = "purchaseorder"
_SCHEME = "scheme"
_DIST = "distributor"
_CUSTORDER = "customerorder"
_EXPIRY_RISK_DAYS = 120
# "Fast mover" = at least this many base units sold in the trailing week.
_FAST_UNITS_PER_WEEK = 7
# Order-when-at-or-below level (base units) until per-medicine levels exist.
_REORDER_LEVEL = 30


class ProcDistributorRow(Base):
    __tablename__ = "proc_distributors"

    name: Mapped[str] = mapped_column(String, primary_key=True)
    terms: Mapped[str] = mapped_column(String, default="")
    min_order: Mapped[int] = mapped_column(Integer, default=0)  # minimum order value in paise (0 = none)
    email: Mapped[str] = mapped_column(String, default="")   # bill sender — the mailbox only fetches from these
    phones: Mapped[str] = mapped_column(String, default="[]")  # JSON list (a distributor may have several)
    pan: Mapped[str] = mapped_column(String, default="")
    gst: Mapped[str] = mapped_column(String, default="")
    dl: Mapped[str] = mapped_column(String, default="")


class ProcPORow(Base):
    __tablename__ = "proc_purchase_orders"

    po_id: Mapped[str] = mapped_column(String, primary_key=True)
    distributor: Mapped[str] = mapped_column(String, index=True)
    lines_json: Mapped[str] = mapped_column(Text, default="[]")
    channel: Mapped[str] = mapped_column(String, default="")   # how a placed order was sent: mail|delivery|whatsapp
    status: Mapped[str] = mapped_column(String, default="draft")  # draft|placed|received|closed


class ProcSchemeRow(Base):
    __tablename__ = "proc_schemes"

    scheme_id: Mapped[str] = mapped_column(String, primary_key=True)
    distributor: Mapped[str] = mapped_column(String, index=True)
    med_id: Mapped[str] = mapped_column(String)
    buy_qty: Mapped[int] = mapped_column(Integer)
    free_qty: Mapped[int] = mapped_column(Integer)
    discount_bps: Mapped[int] = mapped_column(Integer, default=0)
    exp: Mapped[str] = mapped_column(String)
    rate: Mapped[int] = mapped_column(Integer)
    effective_cost: Mapped[int] = mapped_column(Integer, default=0)
    expiry_risk: Mapped[str] = mapped_column(String, default="")
    recommendation: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="evaluated")


class ProcCustomerOrderRow(Base):
    """A customer asked the shop to procure a medicine — the demand signal that
    tops the Buying list. Fed here from the counter/Customer screen; closed when
    ordered or cancelled."""
    __tablename__ = "proc_customer_orders"

    order_id: Mapped[str] = mapped_column(String, primary_key=True)
    customer_id: Mapped[str] = mapped_column(String, default="")
    customer_name: Mapped[str] = mapped_column(String, default="")
    med_id: Mapped[str] = mapped_column(String, default="")
    med_name: Mapped[str] = mapped_column(String, default="")
    qty: Mapped[int] = mapped_column(Integer, default=1)
    needed_by: Mapped[str] = mapped_column(String, default="")
    note: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="open")   # open | ordered | cancelled
    created_at: Mapped[str] = mapped_column(String, default="")
    kind: Mapped[str] = mapped_column(String, default="customer")   # customer | catch
    # when the goods arrive (task 7.2): what was set aside for this order and how the customer was told
    reserved_units: Mapped[int] = mapped_column(Integer, default=0)
    reserved_batch_id: Mapped[str] = mapped_column(String, default="")
    reserved_batch_no: Mapped[str] = mapped_column(String, default="")
    arrived_at: Mapped[str] = mapped_column(String, default="")
    told: Mapped[str] = mapped_column(String, default="")
    source_sale_id: Mapped[str] = mapped_column(String, default="")
    unit: Mapped[str] = mapped_column(String, default="strip")
    pack_size: Mapped[int] = mapped_column(Integer, default=1)
    display_qty: Mapped[int] = mapped_column(Integer, default=1)
    estimated_mrp: Mapped[int] = mapped_column(Integer, default=0)
    upfront_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    paid_amount: Mapped[int] = mapped_column(Integer, default=0)


class ProcRecommendationRow(Base):
    """Owner/pharmacist decisions on reorder recommendations so the system learns
    when recommendations are accepted, adjusted, or skipped (and why)."""
    __tablename__ = "proc_recommendations"

    rec_id: Mapped[str] = mapped_column(String, primary_key=True)
    med_id: Mapped[str] = mapped_column(String, index=True, default="")
    med_name: Mapped[str] = mapped_column(String, default="")
    recommended_qty: Mapped[int] = mapped_column(Integer, default=0)
    decided_qty: Mapped[int] = mapped_column(Integer, default=0)
    action: Mapped[str] = mapped_column(String, default="accepted")  # accepted | modified | skipped
    reason: Mapped[str] = mapped_column(String, default="")
    actor: Mapped[str] = mapped_column(String, default="")
    at: Mapped[str] = mapped_column(String, default="")

@dataclass
class POState:
    exists: bool = False
    status: str = "draft"
    distributor: str = ""


def fold_po(events: list[EventRow]) -> POState:
    st = POState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "PurchaseOrderDrafted":
            st.exists = True
            st.status = "draft"
            st.distributor = p["distributor"]
        elif ev.type == "PurchaseOrderPlaced":
            st.status = "placed"
    return st


@dataclass
class SchemeState:
    exists: bool = False
    status: str = "evaluated"


def fold_scheme(events: list[EventRow]) -> SchemeState:
    st = SchemeState()
    for ev in events:
        if ev.type == "SchemeEvaluated":
            st.exists = True
            st.status = "evaluated"
        elif ev.type == "SchemeAccepted":
            st.status = "accepted"
        elif ev.type == "SchemeDeclined":
            st.status = "declined"
    return st


class DistributorUpsertHandler:
    name = "distributor.upsert"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = DistributorUpsertInput(**payload)
        existing = ctx.session.get(ProcDistributorRow, data.name)
        cur_phones = json.loads(existing.phones) if (existing and existing.phones) else []
        # Merge: only fields PRESENT in the payload change; the rest are preserved,
        # so setting a distributor's mail sender never wipes its GST/DL/phones.
        def pick(key: str, cur):  # noqa: ANN001, ANN202
            return payload[key] if key in payload else cur
        merged = {
            "terms": pick("terms", existing.terms if existing else ""),
            "minOrder": pick("minOrder", existing.min_order if existing else 0),
            "email": pick("email", existing.email if existing else ""),
            "phones": data.phones if "phones" in payload else cur_phones,
            "pan": pick("pan", existing.pan if existing else ""),
            "gst": pick("gst", existing.gst if existing else ""),
            "dl": pick("dl", existing.dl if existing else ""),
        }
        ev = NewEvent(_DIST, data.name, "DistributorUpserted", {"name": data.name, **merged})
        return HandlerResult(events=[ev], result={"name": data.name})


class OrderComposeHandler:
    name = "order.compose"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = OrderComposeInput(**payload)
        if not data.lines:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "order", "an order needs at least one line")
        po_id = ctx.idgen.uuid7()
        lines = [{"medId": ln.medId, "qty": ln.qty} for ln in data.lines]
        ev = NewEvent(_PO, po_id, "PurchaseOrderDrafted", {
            "poId": po_id, "distributor": data.distributor, "lines": lines,
        })
        return HandlerResult(events=[ev], result={"poId": po_id})


class OrderPlaceHandler:
    name = "order.place"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = OrderPlaceInput(**payload)
        st = fold_po(ctx.load(_PO, data.poId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "order", "no such purchase order")
        if st.status != "draft":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "order.status", f"order is {st.status}")
        ev = NewEvent(_PO, data.poId, "PurchaseOrderPlaced", {"poId": data.poId, "distributor": st.distributor})
        return HandlerResult(events=[ev], result={"ok": True})


def _format_scheme_text(buy_qty: int, free_qty: int, discount_bps: int = 0) -> str:
    if free_qty > 0 and discount_bps > 0:
        return f"{buy_qty} + {free_qty} free ({discount_bps / 100:g}% off)"
    if free_qty > 0:
        return f"{buy_qty} + {free_qty} free"
    if discount_bps > 0:
        return f"buy {buy_qty}, {discount_bps / 100:g}% off"
    return ""


class SchemeEvaluateHandler:
    name = "scheme.evaluate"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SchemeEvaluateInput(**payload)
        total = data.buyQty + data.freeQty
        payable_total = round(data.buyQty * data.rate * (10000 - data.discountBps) / 10000) if data.discountBps > 0 else (data.buyQty * data.rate)
        effective = payable_total // total if total else data.rate
        today = ctx.clock.wall_iso()[:10]
        near = (date.fromisoformat(today) + timedelta(days=_EXPIRY_RISK_DAYS)).isoformat()
        risk = "high" if data.exp <= near else "low"        # short-dated bait -> high risk (CON-5)
        recommendation = "decline" if risk == "high" else "accept"
        scheme_id = ctx.idgen.uuid7()
        ev = NewEvent(_SCHEME, scheme_id, "SchemeEvaluated", {
            "schemeId": scheme_id, "distributor": data.distributor, "medId": data.medId,
            "buyQty": data.buyQty, "freeQty": data.freeQty, "discountBps": data.discountBps,
            "exp": data.exp, "rate": data.rate,
            "effectiveCost": effective, "expiryRisk": risk, "recommendation": recommendation,
        })
        return HandlerResult(events=[ev], result={
            "schemeId": scheme_id, "effectiveCost": effective, "expiryRisk": risk, "recommendation": recommendation,
        })


class SchemeAcceptHandler:
    name = "scheme.accept"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SchemeAcceptInput(**payload)
        st = fold_scheme(ctx.load(_SCHEME, data.schemeId))
        if not st.exists:
            raise DomainRejection(ErrorCode.SCHEME_NOT_EVALUATED, "scheme", "evaluate the scheme first")
        if st.status != "evaluated":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "scheme.status", f"scheme is {st.status}")
        ev = NewEvent(_SCHEME, data.schemeId, "SchemeAccepted", {"schemeId": data.schemeId, "qty": data.qty})
        return HandlerResult(events=[ev], result={"ok": True})


class SchemeDeclineHandler:
    name = "scheme.decline"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SchemeDeclineInput(**payload)
        st = fold_scheme(ctx.load(_SCHEME, data.schemeId))
        if not st.exists:
            raise DomainRejection(ErrorCode.SCHEME_NOT_EVALUATED, "scheme", "evaluate the scheme first")
        if st.status != "evaluated":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "scheme.status", f"scheme is {st.status}")
        ev = NewEvent(_SCHEME, data.schemeId, "SchemeDeclined", {"schemeId": data.schemeId, "reason": data.reason})
        return HandlerResult(events=[ev], result={"ok": True})


def _request_total(mrp: int, base_qty: int, pack_size: int, unit: str) -> int:
    if mrp <= 0 or base_qty <= 0:
        return 0
    pack = max(pack_size or 1, 1)
    if pack <= 1 or unit == "unit":
        return mrp * base_qty
    if unit == "strip":
        strips = -(-base_qty // pack)
        return mrp * strips
    return (mrp * base_qty + pack // 2) // pack


class PlaceCustomerOrderHandler:
    """custorder.place — log that a customer wants a medicine we must procure. The
    medicine is resolved to a catalogued product when possible (so it merges into
    the to-order list); an unknown name is kept as-is for a new-medicine order."""
    name = "custorder.place"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = CustomerOrderInput(**payload)
        med_id = data.medId
        if not med_id and data.medName:
            alias = ctx.query("ledger.resolveName", {"name": data.medName})
            if alias:
                med_id = alias["productId"]
        if not med_id and data.medName:
            best = (ctx.query("inventory.resolveProduct", {"name": data.medName}) or {}).get("best")
            if best:
                med_id = best["productId"]
        product = ctx.query("inventory.getProduct", {"id": med_id}) if med_id else None
        pack = max(int((product or {}).get("packSize") or data.packSize or 1), 1)
        unit = data.unit if data.unit in ("strip", "tab", "unit") else ("strip" if pack > 1 else "unit")
        if pack <= 1 and unit in ("strip", "tab"):
            unit = "unit"
        display_qty = data.displayQty if data.displayQty > 0 else (-(-data.qty // pack) if unit == "strip" and pack > 1 else data.qty)
        est_mrp = int(data.estimatedMrp or 0)
        if est_mrp <= 0 and med_id:
            batch = ctx.query("inventory.findSaleableBatch", {"medId": med_id})
            if batch and batch.get("mrp"):
                est_mrp = int(batch["mrp"])
            else:
                supply = (ctx.query("receiving.getSupplyByProduct", {}) or {}).get(med_id)
                if supply and supply.get("mrp"):
                    est_mrp = int(supply["mrp"])
        paid_amt = int(data.paidAmount or 0)
        if data.upfrontPaid and paid_amt <= 0 and est_mrp > 0:
            paid_amt = _request_total(est_mrp, data.qty, pack, unit)
        oid = ctx.idgen.uuid7()
        ev = NewEvent(_CUSTORDER, oid, "CustomerOrderPlaced", {
            "orderId": oid, "customerId": data.customerId, "customerName": data.customerName,
            "medId": med_id, "medName": data.medName, "qty": data.qty,
            "neededBy": data.neededBy, "note": data.note, "kind": data.kind, "createdAt": ctx.clock.wall_iso()[:10],
            "sourceSaleId": data.sourceSaleId or "",
            "unit": unit, "packSize": pack, "displayQty": display_qty,
            "estimatedMrp": est_mrp, "upfrontPaid": bool(data.upfrontPaid), "paidAmount": paid_amt,
        })
        return HandlerResult(events=[ev], result={"orderId": oid, "medId": med_id})


class CloseCustomerOrderHandler:
    name = "custorder.close"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = CustomerOrderCloseInput(**payload)
        row = ctx.session.get(ProcCustomerOrderRow, data.orderId)
        if row is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "customerOrder", "no such customer order")
        if row.status not in ("open", "ordered", "arrived"):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "customerOrder.status", f"order is {row.status}")
        ev = NewEvent(_CUSTORDER, data.orderId, "CustomerOrderClosed", {
            "orderId": data.orderId, "outcome": data.outcome,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class PlaceOrderNowHandler:
    """order.placeNow — place a purchase order to one distributor from the Buying
    preview. Stored intent only (Draft+Placed in one step); it becomes a purchase
    bill at Receiving, never here. Line rate/MRP are snapshotted for reference."""
    name = "order.placeNow"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = PlaceOrderInput(**payload)
        po_id = ctx.idgen.uuid7()
        lines = [
            {"medId": l.medId, "name": l.name, "qty": l.qty, "packSize": l.packSize,
             "purchaseRate": l.purchaseRate, "mrp": l.mrp}
            for l in data.lines
        ]
        events = [
            NewEvent(_PO, po_id, "PurchaseOrderDrafted", {"poId": po_id, "distributor": data.distributor, "lines": lines, "channel": data.channel}),
            NewEvent(_PO, po_id, "PurchaseOrderPlaced", {"poId": po_id, "distributor": data.distributor}),
        ]
        return HandlerResult(events=events, result={"poId": po_id})


class ProcDistributorProjector:
    name = "proc_distributors"
    context = "procurement"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "DistributorUpserted"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        row = session.get(ProcDistributorRow, p["name"])
        if row is None:
            session.add(ProcDistributorRow(
                name=p["name"], terms=p.get("terms", ""), min_order=int(p.get("minOrder", 0) or 0),
                email=p.get("email", ""), phones=json.dumps(p.get("phones", [])), pan=p.get("pan", ""),
                gst=p.get("gst", ""), dl=p.get("dl", ""),
            ))
        else:
            row.terms = p.get("terms", row.terms)
            if "minOrder" in p:
                row.min_order = int(p.get("minOrder") or 0)
            row.email = p.get("email", "")
            row.phones = json.dumps(p.get("phones", []))
            row.pan = p.get("pan", "")
            row.gst = p.get("gst", "")
            row.dl = p.get("dl", "")

    def reset(self, session: Session) -> None:
        session.execute(delete(ProcDistributorRow))


class ProcPOProjector:
    name = "proc_purchase_orders"
    context = "procurement"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("PurchaseOrderDrafted", "PurchaseOrderPlaced", "GoodsAccepted")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "PurchaseOrderDrafted":
            if session.get(ProcPORow, p["poId"]) is None:
                session.add(ProcPORow(
                    po_id=p["poId"], distributor=p["distributor"], lines_json=json.dumps(p["lines"]),
                    channel=p.get("channel", ""), status="draft",
                ))
        elif ev.type == "PurchaseOrderPlaced":
            row = session.get(ProcPORow, p["poId"])
            if row is not None:
                row.status = "placed"
        elif ev.type == "GoodsAccepted":
            # close the oldest open order for that distributor (fulfilment signal)
            dist = p.get("distributor")
            if dist:
                po = session.execute(
                    select(ProcPORow).where(ProcPORow.distributor == dist, ProcPORow.status == "placed")
                    .order_by(ProcPORow.po_id)
                ).scalars().first()
                if po is not None:
                    po.status = "received"

    def reset(self, session: Session) -> None:
        session.execute(delete(ProcPORow))


class ProcSchemeProjector:
    name = "proc_schemes"
    context = "procurement"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("SchemeEvaluated", "SchemeAccepted", "SchemeDeclined")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "SchemeEvaluated":
            if session.get(ProcSchemeRow, p["schemeId"]) is None:
                session.add(ProcSchemeRow(
                    scheme_id=p["schemeId"], distributor=p["distributor"], med_id=p["medId"],
                    buy_qty=p["buyQty"], free_qty=p["freeQty"], discount_bps=int(p.get("discountBps") or 0),
                    exp=p["exp"], rate=p["rate"],
                    effective_cost=p["effectiveCost"], expiry_risk=p["expiryRisk"],
                    recommendation=p["recommendation"], status="evaluated",
                ))
        else:
            row = session.get(ProcSchemeRow, p["schemeId"])
            if row is not None:
                row.status = "accepted" if ev.type == "SchemeAccepted" else "declined"

    def reset(self, session: Session) -> None:
        session.execute(delete(ProcSchemeRow))


class ProcCustomerOrderProjector:
    name = "proc_customer_orders"
    context = "procurement"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("CustomerOrderPlaced", "CustomerOrderClosed", "CustomerOrderArrived", "CustomerOrderMatched")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "CustomerOrderMatched":              # the name on the order was settled as a catalogue product
            row = session.get(ProcCustomerOrderRow, p["orderId"])
            if row is not None and not row.med_id:
                row.med_id = p["medId"]
            return
        if ev.type == "CustomerOrderArrived":
            row = session.get(ProcCustomerOrderRow, p["orderId"])
            if row is not None and row.status in ("open", "ordered", "arrived"):
                row.status = "arrived"
                row.reserved_units = int(p.get("units", 0))
                row.reserved_batch_id = p.get("batchId", "")
                row.reserved_batch_no = p.get("batchNo", "")
                row.arrived_at = ev.wall
                row.told = p.get("outcome", "")
            return
        if ev.type == "CustomerOrderPlaced":
            if session.get(ProcCustomerOrderRow, p["orderId"]) is None:
                session.add(ProcCustomerOrderRow(
                    order_id=p["orderId"], customer_id=p.get("customerId") or "",
                    customer_name=p.get("customerName") or "", med_id=p.get("medId") or "",
                    med_name=p.get("medName") or "", qty=int(p.get("qty", 1)),
                    needed_by=p.get("neededBy") or "", note=p.get("note") or "",
                    status="open", created_at=p.get("createdAt") or "", kind=p.get("kind") or "customer",
                    source_sale_id=p.get("sourceSaleId") or "",
                    unit=p.get("unit") or "strip",
                    pack_size=max(int(p.get("packSize") or 1), 1),
                    display_qty=int(p.get("displayQty") or p.get("qty") or 1),
                    estimated_mrp=int(p.get("estimatedMrp") or 0),
                    upfront_paid=bool(p.get("upfrontPaid", False)),
                    paid_amount=int(p.get("paidAmount") or 0),
                ))
        elif ev.type == "CustomerOrderClosed":
            row = session.get(ProcCustomerOrderRow, p["orderId"])
            if row is not None:
                row.status = p.get("outcome", "ordered")

    def reset(self, session: Session) -> None:
        session.execute(delete(ProcCustomerOrderRow))


def _po_view(row: ProcPORow) -> PurchaseOrderView:
    lines = [OrderLineView(medId=l["medId"], qty=l["qty"]) for l in json.loads(row.lines_json)]
    return PurchaseOrderView(poId=row.po_id, distributor=row.distributor, status=row.status, lines=lines)


def _scheme_view(row: ProcSchemeRow) -> SchemeView:
    return SchemeView(
        schemeId=row.scheme_id, distributor=row.distributor, medId=row.med_id, buyQty=row.buy_qty,
        freeQty=row.free_qty, discountBps=int(row.discount_bps or 0), exp=row.exp, rate=row.rate,
        effectiveCost=row.effective_cost, expiryRisk=row.expiry_risk, recommendation=row.recommendation,
        status=row.status,
    )


class GetIncomingQuery:
    name = "order.getIncoming"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(
            select(ProcPORow).where(ProcPORow.status.in_(("draft", "placed"))).order_by(ProcPORow.po_id.desc())
        ).scalars()
        return [_po_view(r).model_dump() for r in rows]


class GetOrderQuery:
    name = "order.get"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(ProcPORow, params["id"])
        return _po_view(row).model_dump() if row is not None else None


class GetDistributorMasterQuery:
    name = "distributor.getMaster"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(select(ProcDistributorRow).order_by(ProcDistributorRow.name)).scalars()
        return [{
            "name": r.name, "terms": r.terms, "minOrder": int(r.min_order or 0), "email": r.email or "",
            "phones": json.loads(r.phones) if r.phones else [],
            "pan": r.pan or "", "gst": r.gst or "", "dl": r.dl or "",
        } for r in rows]


class GetActiveSchemesQuery:
    name = "scheme.getActive"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(
            select(ProcSchemeRow).where(ProcSchemeRow.status.in_(("evaluated", "accepted"))).order_by(ProcSchemeRow.scheme_id.desc())
        ).scalars()
        # Keep only the latest scheme per (distributor, medId) so superseded schemes are never retained.
        seen: set[tuple[str, str]] = set()
        latest: list[dict] = []
        for r in rows:
            key = (r.distributor, r.med_id)
            if key in seen:
                continue
            seen.add(key)
            latest.append(_scheme_view(r).model_dump())
        return latest


def _order_view(r: ProcCustomerOrderRow, pack: int = 0) -> dict:
    p = max(pack or r.pack_size or 1, 1)
    est_mrp = int(getattr(r, "estimated_mrp", 0) or 0)
    unit = getattr(r, "unit", "strip") or "strip"
    d_qty = int(getattr(r, "display_qty", 0) or 0) or (-(-r.qty // p) if unit == "strip" and p > 1 else r.qty)
    est_total = _request_total(est_mrp, r.qty, p, unit)
    return CustomerOrderView(
        orderId=r.order_id, customerId=r.customer_id or None, customerName=r.customer_name,
        medId=r.med_id or None, medName=r.med_name, qty=r.qty, neededBy=r.needed_by,
        note=r.note, createdAt=r.created_at, kind=r.kind, status=r.status,
        reservedUnits=r.reserved_units, reservedPacks=(r.reserved_units // p) if p > 0 else 0,
        wantedPacks=(-(-r.qty // p)) if p > 0 else 0,
        reservedBatchId=r.reserved_batch_id, reservedBatchNo=r.reserved_batch_no,
        arrivedAt=r.arrived_at, told=r.told,
        unit=unit, packSize=p, displayQty=d_qty,
        estimatedMrp=est_mrp, estimatedTotal=est_total,
        upfrontPaid=bool(getattr(r, "upfront_paid", False)),
        paidAmount=int(getattr(r, "paid_amount", 0) or 0),
    ).model_dump()


class GetOpenCustomerOrdersQuery:
    name = "custorder.getOpen"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(
            select(ProcCustomerOrderRow).where(ProcCustomerOrderRow.status == "open")
            .order_by(ProcCustomerOrderRow.created_at)
        ).scalars()
        return [_order_view(r) for r in rows]


class GetAwaitingCustomerOrdersQuery:
    """`custorder.getAwaiting` - orders whose goods have not arrived yet (asked for, or ordered from a
    distributor), oldest first. What receiving matches a bill against when the goods are accepted."""
    name = "custorder.getAwaiting"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(
            select(ProcCustomerOrderRow).where(ProcCustomerOrderRow.status.in_(("open", "ordered")),
                                               ProcCustomerOrderRow.med_id != "")
            .order_by(ProcCustomerOrderRow.created_at, ProcCustomerOrderRow.order_id)).scalars()
        return [_order_view(r) for r in rows]


class GetArrivedCustomerOrdersQuery:
    """`custorder.getArrived` - orders whose goods are in and set aside, waiting for the customer to collect.
    The pack size is the product's, so the set-aside quantity can be said in strips."""
    name = "custorder.getArrived"

    def read(self, params: dict, session: Session) -> list[dict]:
        from ..inventory.projectors import ProductRow

        rows = list(session.execute(
            select(ProcCustomerOrderRow).where(ProcCustomerOrderRow.status == "arrived")
            .order_by(ProcCustomerOrderRow.arrived_at, ProcCustomerOrderRow.order_id)).scalars())
        packs = {p.product_id: max(int(p.pack_size or 1), 1) for p in session.execute(
            select(ProductRow).where(ProductRow.product_id.in_({r.med_id for r in rows}))).scalars()} if rows else {}
        return [_order_view(r, packs.get(r.med_id, 1)) for r in rows]


def reservations(session: Session, batch_ids: list[str]) -> dict[str, dict]:
    """What is set aside for waiting customers, per batch: {batchId: {"units": n, "for": [names]}}.
    Shown at the counter as a note. It is never enforced (plan D4)."""
    if not batch_ids:
        return {}
    out: dict[str, dict] = {}
    for r in session.execute(select(ProcCustomerOrderRow).where(
            ProcCustomerOrderRow.status == "arrived", ProcCustomerOrderRow.reserved_batch_id.in_(batch_ids))).scalars():
        entry = out.setdefault(r.reserved_batch_id, {"units": 0, "for": []})
        entry["units"] += r.reserved_units
        entry["for"].append(r.customer_name or "a customer")
    return out


class _Composed:
    """Base for distributor reads that compose Receiving (bills) + Payments (money)
    through the query bus, so the account never keeps its own second ledger."""

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def _q(self, name: str, params: dict | None = None):
        return self._qb.dispatch(Query(name=name, params=params or {})).data


class GetCustomerRequestsQuery(_Composed):
    """`custorder.getRequests` — active customer requests (open / ordered / arrived)
    enriched with floating (unverified mail/import) or accepted bill MRPs and the
    upfront-payment difference so Dashboard/Deliveries flag the pharmacist."""
    name = "custorder.getRequests"

    def read(self, params: dict, session: Session) -> list[dict]:
        include_catch = bool(params.get("includeCatch", False))
        statuses = ("open", "ordered", "arrived")
        stmt = select(ProcCustomerOrderRow).where(ProcCustomerOrderRow.status.in_(statuses))
        if not include_catch:
            stmt = stmt.where(ProcCustomerOrderRow.kind == "customer")
        rows = list(session.execute(stmt.order_by(ProcCustomerOrderRow.order_id.desc())).scalars())
        if not rows:
            return []
        products = {p["productId"]: p for p in (self._q("inventory.listProducts") or [])}
        floating = self._q("receiving.getFloatingMrps") or {"byMedId": {}, "byName": {}}
        by_med = floating.get("byMedId") or {}
        by_name = floating.get("byName") or {}
        supply = self._q("receiving.getSupplyByProduct") or {}

        out: list[dict] = []
        for r in rows:
            pr = products.get(r.med_id or "", {})
            pack = max(int(pr.get("packSize") or r.pack_size or 1), 1)
            view = _order_view(r, pack)
            est_mrp = int(view.get("estimatedMrp") or 0)
            unit = view.get("unit") or "strip"
            fl = (by_med.get(r.med_id) if r.med_id else None) or by_name.get(party_key(r.med_name or ""))
            revised_mrp = 0
            revised_source = ""
            check_floating = False
            fl_inv_no = ""
            fl_dist = ""
            if fl and int(fl.get("mrp") or 0) > 0:
                revised_mrp = int(fl["mrp"])
                revised_source = "floating_bill"
                check_floating = True
                fl_inv_no = str(fl.get("invoiceNo") or "")
                fl_dist = str(fl.get("distributor") or "")
            elif r.reserved_batch_id:
                b = self._q("inventory.getBatch", {"id": r.reserved_batch_id})
                if b and int(b.get("mrp") or 0) > 0:
                    revised_mrp = int(b["mrp"])
                    revised_source = "accepted_bill"
            elif r.med_id and r.med_id in supply and int(supply[r.med_id].get("mrp") or 0) > 0:
                sup_mrp = int(supply[r.med_id]["mrp"])
                if est_mrp == 0 or sup_mrp != est_mrp:
                    revised_mrp = sup_mrp
                    revised_source = "accepted_bill"

            rev_total = _request_total(revised_mrp, r.qty, pack, unit) if revised_mrp > 0 else 0
            paid_amt = int(view.get("paidAmount") or 0)
            est_total = int(view.get("estimatedTotal") or 0)
            delta = 0
            if revised_mrp > 0:
                if view.get("upfrontPaid"):
                    delta = rev_total - paid_amt
                elif est_mrp > 0:
                    delta = rev_total - est_total

            view["revisedMrp"] = revised_mrp
            view["revisedTotal"] = rev_total
            view["mrpDelta"] = delta
            view["revisedSource"] = revised_source
            view["checkFloatingBill"] = check_floating
            view["floatingInvoiceNo"] = fl_inv_no
            view["floatingDistributor"] = fl_dist
            out.append(view)
        return out


def _parse_credit_days(terms: str) -> int:
    """Extract credit period in days from distributor terms (e.g. 'net 30 days', '14 days', '7d')."""
    import re
    if not terms:
        return 0
    m = re.search(r"(?:net\s*|credit\s*)?(\d{1,3})\s*(?:days?|d\b)", terms, re.IGNORECASE)
    if m:
        return int(m.group(1))
    m2 = re.search(r"\bnet\s+(\d{1,3})\b", terms, re.IGNORECASE)
    return int(m2.group(1)) if m2 else 0


def _parse_min_order(terms: str, explicit_min_order: int = 0) -> int:
    """Return explicit min_order (paise) or extract from terms if written like 'min 500' or 'min ₹500'."""
    import re
    if explicit_min_order and explicit_min_order > 0:
        return int(explicit_min_order)
    if not terms:
        return 0
    m = re.search(r"(?:min(?:imum)?(?:\s+order)?\s*(?:value|rs\.?|inr|\u20b9)?\s*)(\d+(?:\.\d{1,2})?)", terms, re.IGNORECASE)
    if m:
        return round(float(m.group(1)) * 100)
    return 0


def _bill_due_fields(bill_date: str, credit_days: int, today_d: date, unpaid: bool) -> dict:
    if credit_days <= 0 or not bill_date:
        return {"dueDate": "", "daysUntilDue": None, "dueSoon": False, "overdue": False}
    try:
        due_d = date.fromisoformat(bill_date[:10]) + timedelta(days=credit_days)
    except ValueError:
        return {"dueDate": "", "daysUntilDue": None, "dueSoon": False, "overdue": False}
    days_until = (due_d - today_d).days
    return {
        "dueDate": due_d.isoformat(),
        "daysUntilDue": days_until if unpaid else None,
        "dueSoon": bool(unpaid and 0 <= days_until <= 7),
        "overdue": bool(unpaid and days_until < 0),
    }


def _today_date(session: Session) -> date:
    wall = session.query(EventRow.wall).order_by(EventRow.hlc.desc()).first()
    try:
        return date.fromisoformat(wall[0][:10]) if wall and wall[0] else date.today()
    except ValueError:
        return date.today()


class GetDistributorDirectoryQuery(_Composed):
    """distributor.getDirectory — the landing list. Each row is a distributor, the
    sum of their UNPAID bills (plus any bounce penalty), credit notes, due-soon
    counts, and their most recent purchase bill. The pinned total is Σ owed."""

    name = "distributor.getDirectory"

    def read(self, params: dict, session: Session) -> dict:
        today_d = _today_date(session)
        master_list = self._q("distributor.getMaster") or []
        master_by_name = {m["name"]: m for m in master_list}
        masters = set(master_by_name.keys())
        settled = self._q("payments.getBillSettlements") or {}
        due_rows = {d["name"]: d for d in (self._q("payments.getDue") or [])}
        invoices = self._q("receiving.getInvoicesByDistributor")   # all, newest-first
        owed: dict[str, int] = {}
        latest: dict[str, dict] = {}
        counts: dict[str, int] = {}
        due_soon: dict[str, int] = {}
        overdue_cnt: dict[str, int] = {}
        for inv in invoices:
            name = inv["distributor"]
            counts[name] = counts.get(name, 0) + 1
            latest.setdefault(name, inv)           # first seen == newest
            if inv["status"] == "accepted":
                st = settled.get(inv["invoiceId"], {})
                if not st.get("paid", False):
                    owed[name] = owed.get(name, 0) + inv["amount"] + st.get("penalty", 0)
                    info = master_by_name.get(name, {})
                    cdays = _parse_credit_days(info.get("terms", ""))
                    df = _bill_due_fields(inv.get("date", ""), cdays, today_d, unpaid=True)
                    if df["dueSoon"]:
                        due_soon[name] = due_soon.get(name, 0) + 1
                    if df["overdue"]:
                        overdue_cnt[name] = overdue_cnt.get(name, 0) + 1
        rows = []
        for name in (masters | set(latest) | set(due_rows.keys())):
            info = master_by_name.get(name, {})
            terms = info.get("terms", "")
            cdays = _parse_credit_days(terms)
            min_ord = _parse_min_order(terms, int(info.get("minOrder") or 0))
            pay_info = due_rows.get(name, {})
            app_cn = int(pay_info.get("appliedCn") or 0)
            pend_cn = int(pay_info.get("pendingCns") or 0)
            raw_owed = owed.get(name, 0)
            net_owed = max(0, raw_owed - app_cn)
            rows.append(
                DistributorDirectoryRow(
                    name=name,
                    terms=terms,
                    creditDays=cdays,
                    minOrder=min_ord,
                    owed=raw_owed,
                    appliedCn=app_cn,
                    pendingCns=pend_cn,
                    netOwed=net_owed,
                    dueSoonCount=due_soon.get(name, 0),
                    overdueCount=overdue_cnt.get(name, 0),
                    lastBillId=(latest.get(name) or {}).get("invoiceId", ""),
                    lastBillNo=(latest.get(name) or {}).get("invoiceNo", ""),
                    lastBillDate=(latest.get(name) or {}).get("date", ""),
                    billCount=counts.get(name, 0),
                )
            )
        rows.sort(key=lambda r: (-r.owed, -r.pendingCns, r.name))   # most pressing first
        return DistributorDirectoryView(
            totalOwed=sum(r.owed for r in rows),
            totalNetOwed=sum(r.netOwed for r in rows),
            totalPendingCns=sum(r.pendingCns for r in rows),
            dueSoonBillCount=sum(r.dueSoonCount for r in rows),
            overdueBillCount=sum(r.overdueCount for r in rows),
            rows=rows,
        ).model_dump()


class GetDistributorAccountQuery(_Composed):
    """distributor.getAccount — one distributor's purchase bills, each simply Paid
    or Unpaid (the pharmacist decides which, in any order). Owed is Σ unpaid
    (amount + any accrued bounce penalty); a paid bill carries how and when it was
    settled. Also surfaces credit notes (expected, received, applied) and due dates."""

    name = "distributor.getAccount"

    def read(self, params: dict, session: Session) -> dict:
        distributor = params["distributor"]
        today_d = _today_date(session)
        master = {m["name"]: m for m in self._q("distributor.getMaster")}
        info = master.get(distributor, {})
        terms = info.get("terms", "")
        cdays = _parse_credit_days(terms)
        min_ord = _parse_min_order(terms, int(info.get("minOrder") or 0))
        settled = self._q("payments.getBillSettlements", {"distributor": distributor}) or {}
        invoices = self._q("receiving.getInvoicesByDistributor", {"distributor": distributor})
        tn = self._q("payments.getTrueNet", {"distributor": distributor}) or {}
        cns = self._q("payments.getPendingCreditNotes", {"distributor": distributor, "includeApplied": True}) or []
        gross = paid_amount = owed = 0
        bills = []
        for inv in invoices:                                   # newest-first for display
            accepted = inv["status"] == "accepted"
            st = settled.get(inv["invoiceId"], {})
            is_paid = bool(st.get("paid", False))
            penalty = st.get("penalty", 0)
            amount = inv["amount"]
            unpaid = bool(accepted and not is_paid)
            outstanding = amount + penalty if unpaid else 0
            if accepted:
                gross += amount
                paid_amount += amount if is_paid else 0
                owed += outstanding
            df = _bill_due_fields(inv.get("date", ""), cdays, today_d, unpaid=unpaid)
            bills.append(DistributorBillView(
                invoiceId=inv["invoiceId"], invoiceNo=inv["invoiceNo"], date=inv["date"],
                dueDate=df["dueDate"], daysUntilDue=df["daysUntilDue"],
                dueSoon=df["dueSoon"], overdue=df["overdue"],
                status=inv["status"], amount=amount, penalty=penalty, outstanding=outstanding,
                paid=is_paid, paidAt=st.get("paidAt", ""), method=st.get("method", ""),
                reference=st.get("reference", ""),
            ))
        app_cn = int(tn.get("appliedCn") or 0)
        pend_cn = int(tn.get("pendingCns") or 0)
        return DistributorAccountView(
            distributor=distributor, terms=terms, creditDays=cdays, minOrder=min_ord,
            gross=gross, paidAmount=paid_amount, owed=owed,
            appliedCn=app_cn, pendingCns=pend_cn, netOwed=max(0, owed - app_cn),
            creditNotes=cns, bills=bills,
            phones=info.get("phones", []), email=info.get("email", ""),
            pan=info.get("pan", ""), gst=info.get("gst", ""), dl=info.get("dl", ""),
        ).model_dump()



class GetToOrderQuery(_Composed):
    """order.getSuggestions {days?, horizonDays?, level?, fast?} — the ranked "what to order"
    list. Tier 1 = customer orders (on top), Tier 2 = fast movers / short-shelf-
    life stock, Tier 3 = recently-sold stock that has run low. Well-stocked fast
    movers are shown too. Accounts for usable unreserved stock and incoming POs."""
    name = "order.getSuggestions"

    def read(self, params: dict, session: Session) -> dict:
        days = int(params.get("days") or 7)
        horizon_days = int(params.get("horizonDays") or 30)
        level = int(params.get("level") or _REORDER_LEVEL)
        fast_at = int(params.get("fast") or _FAST_UNITS_PER_WEEK)
        wall = session.query(EventRow.wall).order_by(EventRow.hlc.desc()).first()
        today = date.fromisoformat((wall[0][:10] if wall else date.today().isoformat()))
        today_iso = today.isoformat()
        week_from = (today - timedelta(days=days - 1)).isoformat()
        month_from = (today - timedelta(days=max(horizon_days - 1, 1))).isoformat()
        recent_from = (today - timedelta(days=1)).isoformat()   # yesterday + today

        products = {p["productId"]: p for p in self._q("inventory.listProducts")}
        week = (self._q("report.salesByProduct", {"from": week_from, "to": today_iso}) or {}).get("byProduct", {})
        month = (self._q("report.salesByProduct", {"from": month_from, "to": today_iso}) or {}).get("byProduct", {})
        recent = (self._q("report.salesByProduct", {"from": recent_from, "to": today_iso}) or {}).get("byProduct", {})
        short_life = {e["productId"] for e in self._q("inventory.getExpiring") if e.get("status") == "short_dated"}
        runlow = {r["productId"] for r in (self._q("inventory.getRunningLow", {"level": level}) or {}).get("rows", [])}
        supply = self._q("receiving.getSupplyByProduct") or {}
        master_list = self._q("distributor.getMaster") or []
        dist_meta: dict[str, dict] = {}
        for m in master_list:
            t = m.get("terms", "")
            dist_meta[m["name"]] = {
                "terms": t,
                "creditDays": _parse_credit_days(t),
                "minOrder": _parse_min_order(t, int(m.get("minOrder") or 0)),
            }
        scheme_by_key: dict[tuple[str, str], str] = {}
        for s in (self._q("scheme.getActive") or []):
            scheme_by_key.setdefault(
                (s["distributor"], s["medId"]),
                _format_scheme_text(s["buyQty"], s["freeQty"], int(s.get("discountBps") or 0)),
            )
        on_order: dict[str, int] = {}
        for po in (self._q("order.getIncoming") or []):
            for ln in po.get("lines", []):
                on_order[ln["medId"]] = on_order.get(ln["medId"], 0) + int(ln.get("qty", 0))

        # Arrived customer orders set aside on the shelf reduce usable unreserved stock.
        reserved_by_pid: dict[str, int] = {}
        for arr in (self._q("custorder.getArrived") or []):
            apid = arr.get("medId")
            if apid:
                reserved_by_pid[apid] = reserved_by_pid.get(apid, 0) + int(arr.get("reservedUnits") or 0)

        # customer demand: merge into the product master when the med is known,
        # else keep as a standalone new-medicine order.
        cust_by_pid: dict[str, dict] = {}
        cust_unmatched: list[dict] = []
        for o in self._q("custorder.getOpen"):
            pid = o.get("medId")
            if pid and pid in products:
                agg = cust_by_pid.setdefault(pid, {"qty": 0, "names": [], "ids": [], "neededBy": "", "kinds": set()})
                agg["qty"] += o["qty"]
                agg["ids"].append(o["orderId"])
                agg["kinds"].add(o.get("kind") or "customer")
                if o.get("customerName"):
                    agg["names"].append(o["customerName"])
                nb = o.get("neededBy") or ""
                agg["neededBy"] = nb if not agg["neededBy"] else (min(agg["neededBy"], nb) if nb else agg["neededBy"])
            else:
                cust_unmatched.append(o)

        rows: list[dict] = []
        explicit_level = params.get("level") is not None
        for pid in set(runlow) | set(week) | set(recent) | set(cust_by_pid):
            pr = products.get(pid)
            if pr is None:
                continue
            on_hand = int(pr["onHand"])
            reserved = reserved_by_pid.get(pid, 0)
            usable = max(0, on_hand - reserved)
            oo = on_order.get(pid, 0)
            avail = usable + oo                                  # usable unreserved stock + incoming order
            pack = max(int(pr.get("packSize") or 1), 1)
            prod_level = level if explicit_level else (pack * 3 if pack > 1 else 2)
            wk, rc, mo = week.get(pid, 0), recent.get(pid, 0), month.get(pid, 0)
            cust = cust_by_pid.get(pid, {})
            kinds = cust.get("kinds", set())
            has_customer = "customer" in kinds
            has_catch = "catch" in kinds
            is_fast = wk >= fast_at and oo == 0                  # a fast mover already on order is on the way, not "to order"
            is_short = pid in short_life
            is_out = avail == 0
            # Whole-pack items (creams, syrups, vials) with 0 sales and >=1 in hand are not flagged as low stock.
            has_sales_history = (wk > 0 or mo > 0 or rc > 0)
            is_low = 0 < avail <= prod_level and (pack > 1 or has_sales_history)
            reasons: list[str] = []
            if has_customer:
                reasons.append("customer")
            elif has_catch:
                reasons.append("catch")
            if is_fast:
                reasons.append("fast")
            if rc > 0 and avail <= prod_level:
                reasons.append("recent")
            if is_out:
                reasons.append("out")
            elif is_low:
                reasons.append("low")
            if not reasons:
                continue
            tier = 1 if has_customer else 2 if has_catch else (3 if (is_fast or is_short) else 4)
            sup = supply.get(pid, {})
            dist = sup.get("distributor", "")
            dmeta = dist_meta.get(dist, {})
            # Rolling demand target (~2 weeks of observed pace); fall back conservatively for cold-start items.
            target = wk * 2
            base = max(cust.get("qty", 0), max(0, target - avail))
            if base == 0 and (is_out or is_low):
                base = max(pack, prod_level)                          # restock to about the level (3 packs / 2 whole packs)
            suggested = ((base + pack - 1) // pack) * pack if base > 0 else 0
            sug_strips = -(-suggested // pack) if pack > 0 else suggested
            confidence = "high" if mo >= pack * 4 else ("medium" if (wk > 0 or mo > 0) else "low")
            expl_parts: list[str] = []
            if has_customer:
                c_strips = -(-cust.get("qty", 0) // pack)
                who = ", ".join(cust.get("names", [])) or "customer"
                expl_parts.append(f"Customer request ({who}: {c_strips} pack{'s' if c_strips != 1 else ''})")
            elif has_catch:
                c_strips = -(-cust.get("qty", 0) // pack)
                expl_parts.append(f"Shortbook ({c_strips} pack{'s' if c_strips != 1 else ''})")
            if is_fast:
                w_strips = -(-wk // pack)
                expl_parts.append(f"Sells ~{w_strips} pack{'s' if w_strips != 1 else ''}/week ({mo} units in 30d)")
            if is_out:
                expl_parts.append("0 usable stock left" + (f" ({reserved} reserved for customer)" if reserved > 0 else ""))
            elif is_low:
                u_strips = usable // pack
                expl_parts.append(f"Only {u_strips} usable pack{'s' if u_strips != 1 else ''} left" + (f" (+{reserved} reserved)" if reserved > 0 else ""))
            if oo > 0:
                expl_parts.append(f"{oo // pack} pack{'s' if (oo // pack) != 1 else ''} already on order")
            expl_parts.append(f"Suggest {sug_strips} ({confidence} confidence)")

            rows.append(ToOrderRow(
                productId=pid, name=pr["brand"], molecule=pr.get("molecule", ""),
                strength=pr.get("strength", ""), form=pr.get("form", ""), packSize=pack,
                onHand=on_hand, reservedUnits=reserved, usableOnHand=usable, onOrder=oo,
                soldRecent=rc, soldWeek=wk, soldMonth=mo, reasons=reasons,
                reasonExplanation=" · ".join(expl_parts), tier=tier,
                distributor=dist, distributorTerms=dmeta.get("terms", ""),
                distributorMinOrder=int(dmeta.get("minOrder") or 0),
                purchaseRate=sup.get("rate", 0), mrp=sup.get("mrp", 0),
                schemeText=scheme_by_key.get((dist, pid), ""),
                customerNames=cust.get("names", []), customerOrderIds=cust.get("ids", []),
                customerQty=cust.get("qty", 0), neededBy=cust.get("neededBy", ""),
                lowShelfLife=is_short, suggestedQty=suggested, confidence=confidence,
            ).model_dump())

        for o in cust_unmatched:
            kind = o.get("kind") or "customer"
            rows.append(ToOrderRow(
                productId="", name=o["medName"], packSize=1, onHand=0, usableOnHand=0, reasons=[kind],
                reasonExplanation=f"Customer requested {o['qty']} unit(s) of {o['medName']} (new medicine)",
                tier=1 if kind == "customer" else 2,
                customerNames=[o["customerName"]] if o.get("customerName") else [],
                customerOrderIds=[o["orderId"]], customerQty=o["qty"], neededBy=o.get("neededBy", ""),
                suggestedQty=o["qty"],
            ).model_dump())

        def _key(r: dict):
            t = r["tier"]
            if t == 1 or t == 2:
                return (t, r["neededBy"] or "9999-99-99", -r["customerQty"])
            if t == 3:
                return (t, -r["soldWeek"], r["onHand"])
            return (t, -r["soldRecent"], r["onHand"])
        rows.sort(key=_key)

        # Build legitimate replenishment top-up suggestions per distributor for minimum-order shortfalls
        in_rows = {r["productId"] for r in rows if r.get("productId")}
        top_up_by_dist: dict[str, list[dict]] = {}
        for pid, pr in products.items():
            sup = supply.get(pid)
            if not sup or not sup.get("distributor"):
                continue
            dist = sup["distributor"]
            rate = int(sup.get("rate") or 0)
            if rate <= 0:
                continue
            pack = max(int(pr.get("packSize") or 1), 1)
            on_hand = int(pr["onHand"])
            reserved = reserved_by_pid.get(pid, 0)
            usable = max(0, on_hand - reserved)
            oo = on_order.get(pid, 0)
            avail = usable + oo
            mo_sold = month.get(pid, 0)
            wk_sold = week.get(pid, 0)
            demand_30d = max(mo_sold, wk_sold * 4)
            # Only include legitimate replenishment demand: where 30-day demand exceeds current usable + incoming stock,
            # or stock is below reorder level and has been stocked/sold before. Never add arbitrary dead stock!
            need_units = max(0, demand_30d - avail)
            if need_units <= 0 and avail <= level and (mo_sold > 0 or pid in runlow):
                need_units = max(0, level - avail)
            if need_units <= 0:
                continue
            strips_need = max(1, -(-need_units // pack))
            why = (
                f"Sold {mo_sold} units in last {horizon_days}d, {usable // pack} strip(s) usable in hand — "
                f"adding {strips_need} strip(s) covers {horizon_days}-day demand"
                if mo_sold > 0
                else f"Usable stock ({usable // pack} strip(s)) is at/below reorder level — restock {strips_need} strip(s)"
            )
            top_up_by_dist.setdefault(dist, []).append({
                "productId": pid,
                "name": pr["brand"],
                "packSize": pack,
                "usableOnHand": usable,
                "onOrder": oo,
                "soldMonth": mo_sold,
                "suggestedStrips": strips_need,
                "suggestedUnits": strips_need * pack,
                "perStripCost": rate,
                "mrp": int(sup.get("mrp") or 0),
                "lineCost": strips_need * rate,
                "alreadyInList": pid in in_rows,
                "reason": why,
            })
        for dist_items in top_up_by_dist.values():
            dist_items.sort(key=lambda x: (-x["soldMonth"], x["usableOnHand"]))

        return ToOrderView(
            rows=rows,
            customerCount=sum(1 for r in rows if "customer" in r["reasons"]),
            catchCount=sum(1 for r in rows if "catch" in r["reasons"]),
            fastCount=sum(1 for r in rows if "fast" in r["reasons"]),
            restockCount=sum(1 for r in rows if any(x in r["reasons"] for x in ("recent", "low", "out"))),
            sentCount=len(self._q("order.getPlaced") or []),
            distributorMeta=dist_meta,
            topUpByDistributor=top_up_by_dist,
        ).model_dump()


class GetTopUpSuggestionsQuery(_Composed):
    """order.getTopUpSuggestions {distributor, currentTotal?, minOrder?, horizonDays?, excludeMedIds?}
    Assess legitimate additional replenishment demand from a distributor to meet their minimum order value,
    without ever adding arbitrary products that have no legitimate demand."""
    name = "order.getTopUpSuggestions"

    def read(self, params: dict, session: Session) -> dict:
        distributor = params.get("distributor") or ""
        horizon_days = int(params.get("horizonDays") or 30)
        exclude = set(params.get("excludeMedIds") or [])
        sug = self._q("order.getSuggestions", {"horizonDays": horizon_days}) or {}
        dmeta = (sug.get("distributorMeta") or {}).get(distributor, {})
        min_order = int(params.get("minOrder") if params.get("minOrder") is not None else (dmeta.get("minOrder") or 0))
        current_total = int(params.get("currentTotal") or 0)
        shortfall = max(0, min_order - current_total)
        candidates = [
            c for c in (sug.get("topUpByDistributor") or {}).get(distributor, [])
            if c["productId"] not in exclude
        ]
        recommended: list[dict] = []
        covered = 0
        for c in candidates:
            if covered >= shortfall and shortfall > 0:
                break
            recommended.append(c)
            covered += int(c["lineCost"])
        can_reach = (current_total + covered) >= min_order if min_order > 0 else True
        options = [] if can_reach else [
            {"id": "wait", "label": "Keep as draft and wait for more demand"},
            {"id": "switch_supplier", "label": "Check another distributor with lower or no minimum order"},
            {"id": "counter_pickup", "label": "Send via delivery boy / counter pickup if distributor allows"},
        ]
        return {
            "distributor": distributor,
            "minOrder": min_order,
            "currentTotal": current_total,
            "shortfall": shortfall,
            "horizonDays": horizon_days,
            "recommended": recommended,
            "additionalTotal": covered,
            "newTotal": current_total + covered,
            "canReachMinimum": can_reach,
            "optionsWhenShort": options,
        }


class GetSuppliersQuery(_Composed):
    """order.getSuppliers {medId} — the distributor/scheme comparison for one
    medicine: every distributor who has supplied it, their per-strip cost and MRP,
    and any active scheme, cheapest effective cost first. The editable order qty
    lives on the client; this only supplies the options."""

    name = "order.getSuppliers"

    def read(self, params: dict, session: Session) -> dict:
        med_id = params.get("medId") or params.get("id") or ""
        product = self._q("inventory.getProduct", {"id": med_id}) if med_id else None
        pack = max(int((product or {}).get("packSize") or 1), 1)
        all_prods = {p["productId"]: p for p in (self._q("inventory.listProducts") or [])} if med_id else {}
        on_hand = int((all_prods.get(med_id) or {}).get("onHand") or 0)
        reserved = sum(
            int(a.get("reservedUnits") or 0)
            for a in (self._q("custorder.getArrived") or [])
            if a.get("medId") == med_id
        ) if med_id else 0
        usable_on_hand = max(0, on_hand - reserved)
        on_order = sum(
            int(ln.get("qty") or 0)
            for po in (self._q("order.getIncoming") or [])
            for ln in po.get("lines", [])
            if ln.get("medId") == med_id
        ) if med_id else 0
        today_d = _today_date(session)
        month_from = (today_d - timedelta(days=29)).isoformat()
        sold_month = int(((self._q("report.salesByProduct", {"from": month_from, "to": today_d.isoformat()}) or {}).get("byProduct") or {}).get(med_id, 0)) if med_id else 0
        master_by_name = {m["name"]: m for m in (self._q("distributor.getMaster") or [])}
        suppliers = self._q("receiving.getSuppliersForProduct", {"medId": med_id}) or []
        scheme_by_dist: dict[str, dict] = {}
        for s in (self._q("scheme.getActive") or []):
            if s.get("medId") == med_id:
                scheme_by_dist.setdefault(s["distributor"], s)  # newest active scheme wins
        # what each distributor's own bills say a strip really cost (after free packs and cash discount)
        history = {party_key(h["distributor"]): h for h in (self._q("ledger.getOfferHistory", {"productId": med_id}) or [])} if med_id else {}
        known = {party_key(s["distributor"]) for s in suppliers}
        suppliers = suppliers + [{"distributor": h["distributor"], "rate": h["latest"]["rate"], "mrp": h["latest"]["mrp"],
                                  "date": h["latest"]["date"]} for k, h in history.items() if k not in known]
        for s_dist, sc_row in scheme_by_dist.items():
            if party_key(s_dist) not in known and party_key(s_dist) not in history:
                suppliers.append({"distributor": s_dist, "rate": sc_row["rate"], "mrp": sc_row["rate"], "date": ""})
        rows = []
        for sup in suppliers:
            dist = sup["distributor"]
            rate = int(sup.get("rate") or 0)
            mrp = int(sup.get("mrp") or 0)
            sc = scheme_by_dist.get(dist)
            bill = (history.get(party_key(dist)) or {}).get("latest") or {}
            net = int(bill.get("netPerPack") or 0)
            effective = int(sc["effectiveCost"]) if (sc and sc.get("effectiveCost")) else (net or rate)
            d_info = master_by_name.get(dist, {})
            d_terms = d_info.get("terms", "")
            rows.append(SupplierOption(
                distributor=dist, perStripCost=rate, mrp=mrp, effectiveCost=effective,
                schemeBuyQty=int((sc or {}).get("buyQty", 0)), schemeFreeQty=int((sc or {}).get("freeQty", 0)),
                schemeDiscountBps=int((sc or {}).get("discountBps", 0)),
                schemeExp=str((sc or {}).get("exp", "")),
                schemeExpiryRisk=str((sc or {}).get("expiryRisk", "")),
                schemeRecommendation=str((sc or {}).get("recommendation", "")),
                schemeText=_format_scheme_text(
                    int((sc or {}).get("buyQty", 0)),
                    int((sc or {}).get("freeQty", 0)),
                    int((sc or {}).get("discountBps", 0)),
                ) if sc else "",
                lastDate=sup.get("date", ""),
                terms=d_terms,
                creditDays=_parse_credit_days(d_terms),
                minOrder=_parse_min_order(d_terms, int(d_info.get("minOrder") or 0)),
                billNetPerStrip=net, billFreePacks=int(bill.get("freePacks") or 0), billDiscountBps=bill.get("discountBps"),
                billedOn=bill.get("date", ""), billCount=len((history.get(party_key(dist)) or {}).get("entries") or []),
            ).model_dump())
        rows.sort(key=lambda r: (r["effectiveCost"] or r["perStripCost"], r["distributor"]))
        return SuppliersView(
            medId=med_id, name=(product or {}).get("brand", ""), packSize=pack,
            onHand=on_hand, usableOnHand=usable_on_hand, onOrder=on_order, soldMonth=sold_month,
            rows=rows,
        ).model_dump()


class GetPlacedOrdersQuery:
    """order.getPlaced {distributor?} — orders already sent to distributors and
    awaiting delivery. They persist (never vanish on send) until Receiving
    reconciles them; a shortfall then re-surfaces on the to-order list. Only
    channel-tagged sends appear here (the seed's composed POs are excluded)."""

    name = "order.getPlaced"

    def read(self, params: dict, session: Session) -> list[dict]:
        q = select(ProcPORow).where(ProcPORow.status == "placed", ProcPORow.channel != "")
        dist = params.get("distributor")
        if dist:
            q = q.where(ProcPORow.distributor == dist)
        out = []
        for row in session.execute(q.order_by(ProcPORow.po_id.desc())).scalars():
            rich = []
            total = 0
            for l in json.loads(row.lines_json):
                pack = max(int(l.get("packSize") or 1), 1)
                strips = -(-int(l.get("qty") or 0) // pack)      # ceil base units -> strips
                rate = int(l.get("purchaseRate") or 0)
                amount = strips * rate
                total += amount
                rich.append(PlacedLine(
                    medId=l.get("medId", ""), name=l.get("name", ""), strips=strips,
                    packSize=pack, perStripCost=rate, mrp=int(l.get("mrp") or 0), amount=amount,
                ).model_dump())
            out.append(PlacedOrder(
                poId=row.po_id, distributor=row.distributor, channel=row.channel or "",
                status=row.status, itemCount=len(rich), total=total, lines=rich,
            ).model_dump())
        return out


class RecordRecommendationFeedbackHandler:
    name = "order.recordFeedback"
    context = "procurement"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecommendationFeedbackInput(**(payload or {}))
        rec_id = ctx.idgen.uuid7()
        ev = NewEvent("recommendation", rec_id, "RecommendationDecided", {
            "recId": rec_id, "medId": data.medId, "medName": data.medName,
            "recommendedQty": data.recommendedQty, "decidedQty": data.decidedQty,
            "action": data.action, "reason": data.reason.strip(),
        })
        return HandlerResult(events=[ev], result={"recId": rec_id})


class ProcRecommendationProjector:
    name = "proc_recommendations"
    context = "procurement"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "RecommendationDecided"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if session.get(ProcRecommendationRow, p["recId"]) is not None:
            return
        session.add(ProcRecommendationRow(
            rec_id=p["recId"], med_id=p.get("medId", ""), med_name=p.get("medName", ""),
            recommended_qty=int(p.get("recommendedQty") or 0),
            decided_qty=int(p.get("decidedQty") or 0),
            action=p.get("action", "accepted"), reason=p.get("reason", ""),
            actor=ev.actor or "", at=ev.wall,
        ))

    def reset(self, session: Session) -> None:
        session.execute(delete(ProcRecommendationRow))


class GetRecommendationStatsQuery:
    name = "order.getRecommendationFeedback"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(select(ProcRecommendationRow).order_by(ProcRecommendationRow.rec_id.desc()).limit(100)).scalars()
        return [{
            "recId": r.rec_id, "medId": r.med_id, "medName": r.med_name,
            "recommendedQty": r.recommended_qty, "decidedQty": r.decided_qty,
            "action": r.action, "reason": r.reason, "actor": r.actor, "at": r.at,
        } for r in rows]


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    for h in (
        DistributorUpsertHandler(), OrderComposeHandler(), OrderPlaceHandler(),
        SchemeEvaluateHandler(), SchemeAcceptHandler(), SchemeDeclineHandler(),
        PlaceCustomerOrderHandler(), CloseCustomerOrderHandler(), PlaceOrderNowHandler(),
        RecordRecommendationFeedbackHandler(),
    ):
        command_bus.register(h)
    for q in (
        GetIncomingQuery(), GetOrderQuery(), GetDistributorMasterQuery(), GetActiveSchemesQuery(),
        GetOpenCustomerOrdersQuery(), GetPlacedOrdersQuery(), GetAwaitingCustomerOrdersQuery(),
        GetArrivedCustomerOrdersQuery(), GetCustomerRequestsQuery(query_bus),
        GetDistributorDirectoryQuery(query_bus), GetDistributorAccountQuery(query_bus),
        GetToOrderQuery(query_bus), GetTopUpSuggestionsQuery(query_bus), GetSuppliersQuery(query_bus),
        GetRecommendationStatsQuery(),
    ):
        query_bus.register(q)
    for p in (
        ProcDistributorProjector(), ProcPOProjector(), ProcSchemeProjector(),
        ProcCustomerOrderProjector(), ProcRecommendationProjector(),
    ):
        projections.register(p)
