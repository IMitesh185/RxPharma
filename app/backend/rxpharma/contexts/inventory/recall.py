"""Recall (E05, Module 02) — batch-scoped withdrawal with a full buyer trace.
A recall targets ONE batch (never a molecule, O-4). The same batch number received on two bills is two stock lots
but one batch, so a recall takes every lot of it together (plan D2). Its exposure is the complete
buyer set, folded from settled sales via provenance (O-12) — not a cached list — and each buyer comes with the
bill, the date and, where there is a customer on the bill, their name and phone.
Withdrawal makes the lots non-dispensable (INV-20): the Counter can no longer offer or select them.

Telling customers (task 9.2): ``recall.notifyCustomers`` queues one message per customer who has a phone and has
agreed to messages (the same consent rule as every other message the shop sends, ADR-019); the rest are listed as
people to ring, or as bills with no customer on them. ``recall.markContacted`` records whoever the pharmacist
reached by other means, so the list always shows who is still unreached. Nothing here decides for the pharmacist.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m4 import (
    RecallBuyer, RecallContactedInput, RecallExposureView, RecallIssueInput, RecallNotifyInput, RecallRefInput,
    RecallSummary, RecallView,
)
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent
from ...kernel.names import batch_key

_RECALL = "recall"
_BATCHLOT = "batchlot"


class RecallRow(Base):
    __tablename__ = "inv_recalls"

    recall_id: Mapped[str] = mapped_column(String, primary_key=True)
    batch_id: Mapped[str] = mapped_column(String, index=True)
    reason: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="issued")  # issued|exposure_computed|withdrawn
    issued_hlc: Mapped[str] = mapped_column(String)
    lots_json: Mapped[str] = mapped_column(String, default="[]")   # every lot of the batch number, recalled together


class RecallExposureRow(Base):
    __tablename__ = "inv_recall_exposure"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recall_id: Mapped[str] = mapped_column(String, index=True)
    sale_id: Mapped[str] = mapped_column(String)
    customer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    qty: Mapped[int] = mapped_column(Integer, default=0)
    bill_no: Mapped[str] = mapped_column(String, default="")
    sold_at: Mapped[str] = mapped_column(String, default="")
    customer_name: Mapped[str] = mapped_column(String, default="")
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    opt_in: Mapped[int] = mapped_column(Integer, default=0)
    lot_id: Mapped[str] = mapped_column(String, default="")
    told: Mapped[str] = mapped_column(String, default="")
    contacted: Mapped[str] = mapped_column(String, default="")


@dataclass
class RecallState:
    exists: bool = False
    status: str = "issued"
    batch_id: str = ""
    lots: list[str] = field(default_factory=list)


def fold_recall(events: list[EventRow]) -> RecallState:
    st = RecallState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "RecallIssued":
            st.exists = True
            st.status = "issued"
            st.batch_id = p["batchId"]
            st.lots = list(p.get("lots") or [p["batchId"]])
        elif ev.type == "RecallExposureComputed":
            st.status = "exposure_computed"
        elif ev.type == "RecallWithdrawn":
            st.status = "withdrawn"
    return st


class RecallIssueHandler:
    name = "recall.issue"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecallIssueInput(**payload)
        if ctx.query("inventory.getBatch", {"id": data.batchId}) is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "batch", "no such batch to recall")
        lots = ctx.query("inventory.getSiblingLots", {"batchId": data.batchId}) or [data.batchId]
        recall_id = ctx.idgen.uuid7()
        ev = NewEvent(_RECALL, recall_id, "RecallIssued", {
            "recallId": recall_id, "batchId": data.batchId, "reason": data.reason, "lots": lots,
        })
        return HandlerResult(events=[ev], result={"recallId": recall_id, "batchId": data.batchId, "lots": len(lots)})


class RecallComputeExposureHandler:
    name = "recall.computeExposure"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecallRefInput(**payload)
        st = fold_recall(ctx.load(_RECALL, data.recallId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "recall", "no such recall")
        sold: dict[str, dict] = {}                       # one row per sale, quantities added up across the lots
        for lot in st.lots:
            for b in (ctx.query("search.provenance", {"batch": lot}) or {}).get("buyers", []):
                row = sold.setdefault(b["saleId"], {"saleId": b["saleId"], "customerId": b.get("customerId"), "qty": 0, "lotId": lot})
                row["qty"] += b["qty"]
        batch = ctx.query("inventory.getBatch", {"id": st.batch_id}) or {}
        evidence = ctx.query("ledger.getBatchEvidence", {"productId": batch.get("productId", ""), "batchNo": batch.get("batchNo", "")}) or {}
        when = {s["refId"]: s for s in evidence.get("sales", [])}
        buyers = []
        for row in sold.values():
            customer = ctx.query("customer.get", {"id": row["customerId"]}) if row["customerId"] else None
            seen = when.get(row["saleId"], {})
            sale = None if seen else (ctx.query("sale.getSale", {"id": row["saleId"]}) or {})
            buyers.append({**row, "billNo": seen.get("doc") or (sale or {}).get("billNo") or "", "soldAt": seen.get("at", ""),
                           "customerName": (customer or {}).get("name", ""), "phone": (customer or {}).get("phone"),
                           "optIn": bool((customer or {}).get("optIn"))})
        ev = NewEvent(_RECALL, data.recallId, "RecallExposureComputed", {
            "recallId": data.recallId, "batchId": st.batch_id, "buyers": buyers,
        })
        return HandlerResult(events=[ev], result={"buyerCount": len(buyers)})


class RecallWithdrawHandler:
    name = "recall.withdraw"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecallRefInput(**payload)
        st = fold_recall(ctx.load(_RECALL, data.recallId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "recall", "no such recall")
        if st.status == "withdrawn":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "recall.status", "recall already withdrawn")
        events = [NewEvent(_BATCHLOT, lot, "BatchRecalled", {"batchId": lot, "recallId": data.recallId})
                  for lot in st.lots if (ctx.query("inventory.getBatch", {"id": lot}) or {}).get("status") != "recalled"]
        events.append(NewEvent(_RECALL, data.recallId, "RecallWithdrawn", {"recallId": data.recallId, "batchId": st.batch_id}))
        return HandlerResult(events=events, result={"batchId": st.batch_id, "lots": len(st.lots)})


def _standard_message(name: str, brand: str, batch_no: str, bills: list[str], reason: str) -> str:
    who = f"Hello {name}, " if name else ""
    on = f" ({', '.join(bills)})" if bills else ""
    why = f" Reason: {reason}." if reason else ""
    return (f"{who}the pharmacy has recalled batch {batch_no} of {brand}, which you bought{on}.{why} "
            "Please stop using it and bring it in for a replacement or refund.")


class RecallNotifyHandler:
    """`recall.notifyCustomers {recallId, message?, again?}` - one message per customer, queued for those who have a phone
    and have agreed to messages. Everyone else is recorded as to ring, or as having no customer on the bill, so the list
    shows who still has to be reached some other way."""
    name = "recall.notifyCustomers"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecallNotifyInput(**payload)
        st = fold_recall(ctx.load(_RECALL, data.recallId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "recall", "no such recall")
        exposure = ctx.query("recall.getExposure", {"recallId": data.recallId}) or {"buyers": []}
        if st.status == "issued" and not exposure["buyers"]:
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "recall.status", "work out who bought it first")
        batch = ctx.query("inventory.getBatch", {"id": st.batch_id}) or {}
        product = ctx.query("inventory.getProduct", {"id": batch.get("productId", "")}) or {}
        reason = (ctx.query("recall.getRecalls", {"recallId": data.recallId}) or [{}])[0].get("reason", "")
        by_customer: dict[str, list[dict]] = {}
        events, counts = [], {"queued": 0, "not_opted_in": 0, "no_phone": 0, "no_customer": 0}
        for b in exposure["buyers"]:
            if not b["customerId"]:
                if b["told"] != "no_customer":
                    events.append(NewEvent(_RECALL, data.recallId, "RecallCustomerNotified", {
                        "recallId": data.recallId, "customerId": "", "saleIds": [b["saleId"]], "outcome": "no_customer", "phone": None, "body": "", "kind": "recall"}))
                counts["no_customer"] += 1
                continue
            by_customer.setdefault(b["customerId"], []).append(b)
        for customer_id, bills in by_customer.items():
            first = bills[0]
            if first["told"] == "queued" and not data.again:
                continue
            if not first["phone"]:
                outcome, phone, body = "no_phone", None, ""
            elif not first["optIn"]:
                outcome, phone, body = "not_opted_in", None, ""
            else:
                outcome, phone = "queued", first["phone"]
                body = data.message.strip() or _standard_message(
                    first["customerName"], product.get("brand", "the medicine"), batch.get("batchNo", ""),
                    [f"bill {x['billNo']}" for x in bills if x["billNo"]], reason)
            counts[outcome] += 1
            events.append(NewEvent(_RECALL, data.recallId, "RecallCustomerNotified", {
                "recallId": data.recallId, "customerId": customer_id, "saleIds": [x["saleId"] for x in bills],
                "outcome": outcome, "phone": phone, "body": body, "kind": "recall"}))
        return HandlerResult(events=events, result=counts)


class RecallContactedHandler:
    """`recall.markContacted {recallId, saleId | customerId, how}` - the pharmacist reached them some other way."""
    name = "recall.markContacted"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecallContactedInput(**payload)
        if not (data.saleId or data.customerId):
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "recall.contact", "say which bill or which customer")
        exposure = ctx.query("recall.getExposure", {"recallId": data.recallId})
        if exposure is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "recall", "no such recall")
        sales = [b["saleId"] for b in exposure["buyers"]
                 if (data.saleId and b["saleId"] == data.saleId) or (data.customerId and b["customerId"] == data.customerId)]
        if not sales:
            raise DomainRejection(ErrorCode.NOT_FOUND, "recall.buyer", "that bill or customer is not on this recall")
        return HandlerResult(events=[NewEvent(_RECALL, data.recallId, "RecallBuyerContacted", {
            "recallId": data.recallId, "saleIds": sales, "how": data.how})], result={"bills": len(sales)})


class RecallProjector:
    name = "inv_recalls"
    context = "inventory"
    version = 2

    def handles(self, event_type: str) -> bool:
        return event_type in ("RecallIssued", "RecallExposureComputed", "RecallWithdrawn", "RecallCustomerNotified", "RecallBuyerContacted")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "RecallIssued":
            if session.get(RecallRow, p["recallId"]) is None:
                session.add(RecallRow(
                    recall_id=p["recallId"], batch_id=p["batchId"], reason=p.get("reason", ""),
                    status="issued", issued_hlc=ev.hlc, lots_json=json.dumps(p.get("lots") or [p["batchId"]]),
                ))
        elif ev.type == "RecallExposureComputed":
            row = session.get(RecallRow, p["recallId"])
            if row is not None:
                row.status = "exposure_computed"
            # work already done survives a recount: who was told and who was reached stay with the bill
            before = {e.sale_id: (e.told, e.contacted) for e in session.execute(
                select(RecallExposureRow).where(RecallExposureRow.recall_id == p["recallId"])).scalars()}
            session.execute(delete(RecallExposureRow).where(RecallExposureRow.recall_id == p["recallId"]))
            for b in p.get("buyers", []):
                told, contacted = before.get(b["saleId"], ("", ""))
                session.add(RecallExposureRow(
                    recall_id=p["recallId"], sale_id=b["saleId"], customer_id=b.get("customerId"), qty=b["qty"],
                    bill_no=b.get("billNo", ""), sold_at=b.get("soldAt", ""), customer_name=b.get("customerName", ""),
                    phone=b.get("phone"), opt_in=1 if b.get("optIn") else 0, lot_id=b.get("lotId", ""),
                    told=told, contacted=contacted,
                ))
        elif ev.type == "RecallWithdrawn":
            row = session.get(RecallRow, p["recallId"])
            if row is not None:
                row.status = "withdrawn"
        elif ev.type in ("RecallCustomerNotified", "RecallBuyerContacted"):
            for e in session.execute(select(RecallExposureRow).where(
                    RecallExposureRow.recall_id == p["recallId"], RecallExposureRow.sale_id.in_(p.get("saleIds", [])))).scalars():
                if ev.type == "RecallCustomerNotified":
                    e.told = p["outcome"]
                else:
                    e.contacted = p["how"]

    def reset(self, session: Session) -> None:
        session.execute(delete(RecallExposureRow))
        session.execute(delete(RecallRow))


def _recall_view(session: Session, row: RecallRow) -> RecallView:
    from .projectors import BatchLotRow, ProductRow

    n = session.execute(
        select(RecallExposureRow).where(RecallExposureRow.recall_id == row.recall_id)
    ).scalars().all()
    lot = session.get(BatchLotRow, row.batch_id)
    product = session.get(ProductRow, lot.product_id) if lot else None
    return RecallView(
        recallId=row.recall_id, batchId=row.batch_id, reason=row.reason, status=row.status, buyerCount=len(n),
        batchNo=lot.batch_no if lot else "", brand=product.brand if product else "",
        lotCount=len(json.loads(row.lots_json or "[]")) or 1,
    )


class GetRecallsQuery:
    name = "recall.getRecalls"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(RecallRow).order_by(RecallRow.issued_hlc.desc())
        if params.get("recallId"):
            stmt = stmt.where(RecallRow.recall_id == params["recallId"])
        return [_recall_view(session, r).model_dump() for r in session.execute(stmt).scalars()]


class GetSiblingLotsQuery:
    """`inventory.getSiblingLots {batchId}` - every stock lot of the same medicine with the same batch number
    (letters and digits only, so `AB-123` and `AB123` are one batch), the given one first."""
    name = "inventory.getSiblingLots"

    def read(self, params: dict, session: Session) -> list[str]:
        from .projectors import BatchLotRow

        lot = session.get(BatchLotRow, params["batchId"])
        if lot is None:
            return []
        key = batch_key(lot.batch_no)
        same = [b.batch_id for b in session.execute(select(BatchLotRow).where(BatchLotRow.product_id == lot.product_id)
                                                    .order_by(BatchLotRow.exp, BatchLotRow.batch_id)).scalars()
                if b.batch_id != lot.batch_id and key and batch_key(b.batch_no) == key]
        return [lot.batch_id, *same]


def _summary(buyers: list[RecallBuyer]) -> RecallSummary:
    reached = sum(1 for b in buyers if b.told == "queued" or b.contacted)
    return RecallSummary(
        buyers=len(buyers), messaged=sum(1 for b in buyers if b.told == "queued"),
        toCall=sum(1 for b in buyers if b.customerId and b.phone and not b.optIn and not b.contacted),
        noRecord=sum(1 for b in buyers if not (b.customerId and b.phone) and not b.contacted),
        reached=reached, unreached=len(buyers) - reached)


class GetExposureQuery:
    name = "recall.getExposure"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(RecallRow, params["recallId"])
        if row is None:
            return None
        buyers = [
            RecallBuyer(saleId=e.sale_id, customerId=e.customer_id, qty=e.qty, billNo=e.bill_no, soldAt=e.sold_at,
                        customerName=e.customer_name, phone=e.phone, optIn=bool(e.opt_in), lotId=e.lot_id,
                        told=e.told, contacted=e.contacted)
            for e in session.execute(
                select(RecallExposureRow).where(RecallExposureRow.recall_id == row.recall_id).order_by(RecallExposureRow.id)
            ).scalars()
        ]
        return RecallExposureView(
            recallId=row.recall_id, batchId=row.batch_id, status=row.status, buyers=buyers, summary=_summary(buyers),
        ).model_dump()
