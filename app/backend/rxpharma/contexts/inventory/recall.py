"""Recall (E05, Module 02) — batch-scoped withdrawal with a full buyer trace.
A recall targets ONE lot (never a molecule, O-4). Its exposure is the complete
buyer set, folded from settled sales via provenance (O-12) — not a cached list.
Withdrawal makes the lot non-dispensable (INV-20): the Counter can no longer
offer or select it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m4 import RecallBuyer, RecallExposureView, RecallIssueInput, RecallRefInput, RecallView
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_RECALL = "recall"
_BATCHLOT = "batchlot"


class RecallRow(Base):
    __tablename__ = "inv_recalls"

    recall_id: Mapped[str] = mapped_column(String, primary_key=True)
    batch_id: Mapped[str] = mapped_column(String, index=True)
    reason: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="issued")  # issued|exposure_computed|withdrawn
    issued_hlc: Mapped[str] = mapped_column(String)


class RecallExposureRow(Base):
    __tablename__ = "inv_recall_exposure"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recall_id: Mapped[str] = mapped_column(String, index=True)
    sale_id: Mapped[str] = mapped_column(String)
    customer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    qty: Mapped[int] = mapped_column(Integer, default=0)


@dataclass
class RecallState:
    exists: bool = False
    status: str = "issued"
    batch_id: str = ""


def fold_recall(events: list[EventRow]) -> RecallState:
    st = RecallState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "RecallIssued":
            st.exists = True
            st.status = "issued"
            st.batch_id = p["batchId"]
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
        recall_id = ctx.idgen.uuid7()
        ev = NewEvent(_RECALL, recall_id, "RecallIssued", {
            "recallId": recall_id, "batchId": data.batchId, "reason": data.reason,
        })
        return HandlerResult(events=[ev], result={"recallId": recall_id, "batchId": data.batchId})


class RecallComputeExposureHandler:
    name = "recall.computeExposure"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecallRefInput(**payload)
        st = fold_recall(ctx.load(_RECALL, data.recallId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "recall", "no such recall")
        prov = ctx.query("search.provenance", {"batch": st.batch_id}) or {}
        buyers = [
            {"saleId": b["saleId"], "customerId": b.get("customerId"), "qty": b["qty"]}
            for b in prov.get("buyers", [])
        ]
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
        return HandlerResult(events=[
            NewEvent(_BATCHLOT, st.batch_id, "BatchRecalled", {"batchId": st.batch_id, "recallId": data.recallId}),
            NewEvent(_RECALL, data.recallId, "RecallWithdrawn", {"recallId": data.recallId, "batchId": st.batch_id}),
        ], result={"batchId": st.batch_id})


class RecallProjector:
    name = "inv_recalls"
    context = "inventory"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("RecallIssued", "RecallExposureComputed", "RecallWithdrawn")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "RecallIssued":
            if session.get(RecallRow, p["recallId"]) is None:
                session.add(RecallRow(
                    recall_id=p["recallId"], batch_id=p["batchId"], reason=p.get("reason", ""),
                    status="issued", issued_hlc=ev.hlc,
                ))
        elif ev.type == "RecallExposureComputed":
            row = session.get(RecallRow, p["recallId"])
            if row is not None:
                row.status = "exposure_computed"
            session.execute(delete(RecallExposureRow).where(RecallExposureRow.recall_id == p["recallId"]))
            for b in p.get("buyers", []):
                session.add(RecallExposureRow(
                    recall_id=p["recallId"], sale_id=b["saleId"], customer_id=b.get("customerId"), qty=b["qty"],
                ))
        elif ev.type == "RecallWithdrawn":
            row = session.get(RecallRow, p["recallId"])
            if row is not None:
                row.status = "withdrawn"

    def reset(self, session: Session) -> None:
        session.execute(delete(RecallExposureRow))
        session.execute(delete(RecallRow))


def _recall_view(session: Session, row: RecallRow) -> RecallView:
    n = session.execute(
        select(RecallExposureRow).where(RecallExposureRow.recall_id == row.recall_id)
    ).scalars().all()
    return RecallView(
        recallId=row.recall_id, batchId=row.batch_id, reason=row.reason, status=row.status, buyerCount=len(n),
    )


class GetRecallsQuery:
    name = "recall.getRecalls"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(select(RecallRow).order_by(RecallRow.issued_hlc.desc())).scalars()
        return [_recall_view(session, r).model_dump() for r in rows]


class GetExposureQuery:
    name = "recall.getExposure"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(RecallRow, params["recallId"])
        if row is None:
            return None
        buyers = [
            RecallBuyer(saleId=e.sale_id, customerId=e.customer_id, qty=e.qty)
            for e in session.execute(
                select(RecallExposureRow).where(RecallExposureRow.recall_id == row.recall_id)
            ).scalars()
        ]
        return RecallExposureView(
            recallId=row.recall_id, batchId=row.batch_id, status=row.status, buyers=buyers,
        ).model_dump()
