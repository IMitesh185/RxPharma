"""Day + Cash + Readiness (Module 07 §5/§9, W1/W10). The day is an aggregate keyed
by date: Opened(float) -> Trading -> Counted -> Reconciled(variance) -> Closed.
Opening is **gated on cold-chain integrity** (O-2): it cannot complete over an
unresolved excursion. The opening float starts **blank** and the close variance
derives from a real count (O-10). A dated readiness receipt is filed at open and
close and is producible later without a search."""
from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m3 import (
    CashCountInput,
    CashReconView,
    ReadinessReceiptView,
    ReadinessStatusView,
    ReconcileInput,
    SetFloatInput,
    ShopCloseInput,
    ShopOpenInput,
)
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_DAY = "day"


class CashReconRow(Base):
    __tablename__ = "cmp_cash_reconciliations"

    date: Mapped[str] = mapped_column(String, primary_key=True)
    status: Mapped[str] = mapped_column(String, default="opened")  # opened|trading|counted|reconciled|closed
    float_amount: Mapped[int] = mapped_column(Integer, default=0)
    takings: Mapped[int] = mapped_column(Integer, default=0)
    closing_count: Mapped[int] = mapped_column(Integer, default=0)
    variance: Mapped[int] = mapped_column(Integer, default=0)


class ReadinessReceiptRow(Base):
    __tablename__ = "cmp_readiness_receipts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[str] = mapped_column(String, index=True)
    kind: Mapped[str] = mapped_column(String)            # open | close
    cold_ok: Mapped[bool] = mapped_column(default=False)
    cold_has_record: Mapped[bool] = mapped_column(default=False)
    cold_note: Mapped[str] = mapped_column(String, default="")
    float_ok: Mapped[bool] = mapped_column(default=False)
    hlc: Mapped[str] = mapped_column(String)


@dataclass
class DayState:
    exists: bool = False
    state: str = "none"
    float_amount: int = 0
    closing_count: int = 0


def fold_day(events: list[EventRow]) -> DayState:
    st = DayState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "ShopOpened":
            st.exists = True
            st.state = "opened"
        elif ev.type == "FloatSet":
            st.state = "trading"
            st.float_amount = p["amount"]
        elif ev.type == "CashCounted":
            st.state = "counted"
            st.closing_count = p["amount"]
        elif ev.type == "DayReconciled":
            st.state = "reconciled"
        elif ev.type == "DayClosed":
            st.state = "closed"
    return st


def _cold(ctx: HandlerContext) -> dict:
    return ctx.query("inventory.getColdState", {}) or {"state": "intact", "hasRecord": False}


class ShopOpenHandler:
    name = "shop.open"
    context = "compliance"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ShopOpenInput(**(payload or {}))
        date = data.date or ctx.clock.wall_iso()[:10]
        day = fold_day(ctx.load(_DAY, date))
        if day.exists and day.state != "closed":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "day.status", "the day is already open")
        cold = _cold(ctx)
        if cold["state"] == "excursion":  # O-2: cannot open over an unresolved excursion
            raise DomainRejection(ErrorCode.OPEN_BLOCKED, "O-2",
                                  "unresolved cold-chain excursion — disposition it before opening")
        has_record = bool(cold.get("hasRecord"))
        note = "" if has_record else "no overnight cold record"
        return HandlerResult(events=[
            NewEvent(_DAY, date, "ShopOpened", {"date": date}),
            NewEvent(_DAY, date, "ReadinessReceiptFiled", {
                "date": date, "kind": "open", "coldOk": True, "coldHasRecord": has_record,
                "coldNote": note, "floatOk": False,
            }),
        ], result={"date": date})


class CashSetFloatHandler:
    name = "cash.setFloat"
    context = "compliance"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SetFloatInput(**payload)
        day = fold_day(ctx.load(_DAY, data.date))
        if not day.exists or day.state not in ("opened", "trading"):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "day.status", "set the float on an open day")
        return HandlerResult(events=[
            NewEvent(_DAY, data.date, "FloatSet", {"date": data.date, "amount": data.amount}),
        ], result={"ok": True})


class CashCountHandler:
    name = "cash.count"
    context = "compliance"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = CashCountInput(**payload)
        day = fold_day(ctx.load(_DAY, data.date))
        if not day.exists or day.state not in ("trading", "counted"):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "day.status", "count cash on a trading day")
        return HandlerResult(events=[
            NewEvent(_DAY, data.date, "CashCounted", {"date": data.date, "amount": data.amount}),
        ], result={"ok": True})


class CashReconcileHandler:
    name = "cash.reconcile"
    context = "compliance"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ReconcileInput(**payload)
        day = fold_day(ctx.load(_DAY, data.date))
        if not day.exists or day.state != "counted":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "day.status", "count the drawer before reconciling")
        recon = ctx.query("cash.getReconciliation", {"date": data.date}) or {}
        takings = int(recon.get("takings", 0))
        variance = day.closing_count - (day.float_amount + takings)  # O-10: from a real count
        return HandlerResult(events=[
            NewEvent(_DAY, data.date, "DayReconciled", {
                "date": data.date, "floatAmount": day.float_amount, "takings": takings,
                "closingCount": day.closing_count, "variance": variance,
            }),
        ], result={"variance": variance, "takings": takings})


class ShopCloseHandler:
    name = "shop.close"
    context = "compliance"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ShopCloseInput(**payload)
        day = fold_day(ctx.load(_DAY, data.date))
        if not day.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "day", "no such open day")
        if day.state != "reconciled":
            raise DomainRejection(ErrorCode.NOT_RECONCILED, "day.status", "reconcile the drawer before closing")
        cold = _cold(ctx)
        has_record = bool(cold.get("hasRecord"))
        note = "" if has_record else "no cold record for the day"
        return HandlerResult(events=[
            NewEvent(_DAY, data.date, "DayClosed", {"date": data.date}),
            NewEvent(_DAY, data.date, "ReadinessReceiptFiled", {
                "date": data.date, "kind": "close", "coldOk": cold["state"] != "excursion",
                "coldHasRecord": has_record, "coldNote": note, "floatOk": True,
            }),
        ], result={"date": data.date})


# --------------------------------------------------------------------------- #
# Projections                                                                   #
# --------------------------------------------------------------------------- #

class CashProjector:
    name = "cmp_cash_reconciliations"
    context = "compliance"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("ShopOpened", "FloatSet", "SaleSettled", "CashCounted", "DayReconciled", "DayClosed")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "SaleSettled":
            if p.get("method") not in ("cash", "paid"):
                return
            date = ev.wall[:10]
            row = session.get(CashReconRow, date)
            if row is not None and row.status in ("opened", "trading"):
                row.takings += p["total"]
            return
        date = p["date"]
        if ev.type == "ShopOpened":
            if session.get(CashReconRow, date) is None:
                session.add(CashReconRow(date=date, status="opened"))
        else:
            row = session.get(CashReconRow, date)
            if row is None:
                return
            if ev.type == "FloatSet":
                row.float_amount = p["amount"]
                row.status = "trading"
            elif ev.type == "CashCounted":
                row.closing_count = p["amount"]
                row.status = "counted"
            elif ev.type == "DayReconciled":
                row.variance = p["variance"]
                row.takings = p["takings"]
                row.status = "reconciled"
            elif ev.type == "DayClosed":
                row.status = "closed"

    def reset(self, session: Session) -> None:
        session.execute(delete(CashReconRow))


class ReadinessProjector:
    name = "cmp_readiness_receipts"
    context = "compliance"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "ReadinessReceiptFiled"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        session.add(ReadinessReceiptRow(
            date=p["date"], kind=p["kind"], cold_ok=p["coldOk"], cold_has_record=p["coldHasRecord"],
            cold_note=p.get("coldNote", ""), float_ok=p["floatOk"], hlc=ev.hlc,
        ))

    def reset(self, session: Session) -> None:
        session.execute(delete(ReadinessReceiptRow))


# --------------------------------------------------------------------------- #
# Queries                                                                       #
# --------------------------------------------------------------------------- #

def _recon_view(row: CashReconRow) -> CashReconView:
    return CashReconView(
        date=row.date, status=row.status, floatAmount=row.float_amount,
        takings=row.takings, closingCount=row.closing_count, variance=row.variance,
    )


class GetReconciliationQuery:
    name = "cash.getReconciliation"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(CashReconRow, params["date"])
        return _recon_view(row).model_dump() if row is not None else None


class ReadinessStatusQuery:
    name = "readiness.status"

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def read(self, params: dict, session: Session) -> dict:
        date = params.get("date")
        row: CashReconRow | None = None
        if date:
            row = session.get(CashReconRow, date)
        else:
            row = session.execute(
                select(CashReconRow).order_by(CashReconRow.date.desc())
            ).scalars().first()
            date = row.date if row is not None else ""

        from ...contracts.envelopes import Query
        cold = self._qb.dispatch(Query(name="inventory.getColdState", params={})).data

        receipts = [
            ReadinessReceiptView(
                date=r.date, kind=r.kind, coldOk=r.cold_ok, coldHasRecord=r.cold_has_record,
                coldNote=r.cold_note, floatOk=r.float_ok, hlc=r.hlc,
            )
            for r in session.execute(
                select(ReadinessReceiptRow).where(ReadinessReceiptRow.date == date).order_by(ReadinessReceiptRow.id)
            ).scalars()
        ] if date else []

        return ReadinessStatusView(
            date=date, dayState=(row.status if row is not None else "none"),
            coldOk=cold["state"] != "excursion", coldHasRecord=bool(cold.get("hasRecord")),
            coldNote=("" if cold.get("hasRecord") else "no cold record"),
            floatOk=(row is not None and row.status in ("trading", "counted", "reconciled", "closed")),
            reconciliation=(_recon_view(row) if row is not None else None),
            receipts=receipts,
        ).model_dump()
