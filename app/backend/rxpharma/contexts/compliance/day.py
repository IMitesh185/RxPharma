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


class GetDayActionSummaryQuery:
    """`readiness.getActionSummary {date?}` — actionable daily opening and closing
    summary across all modules. Read-only: never automatically submits orders,
    posts payments, or modifies discrepancies."""
    name = "readiness.getActionSummary"

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def _q(self, name: str, params: dict | None = None):
        from ...contracts.envelopes import Query
        return self._qb.dispatch(Query(name=name, params=params or {})).data

    def read(self, params: dict, session: Session) -> dict:
        from datetime import date as dt_date
        st = self._q("readiness.status", params) or {}
        wall = session.query(EventRow.wall).order_by(EventRow.hlc.desc()).first()
        today_str = st.get("date") or (wall[0][:10] if wall and wall[0] else dt_date.today().isoformat())
        try:
            today_d = dt_date.fromisoformat(today_str[:10])
        except ValueError:
            today_d = dt_date.today()

        cold = self._q("inventory.getColdState") or {"state": "intact", "hasRecord": False}
        daybook = self._q("report.dayBook", {"date": today_str}) or {"total": 0, "count": 0, "byMethod": {}}
        counters = self._q("sale.getCounters") or []
        open_cust_reqs = self._q("custorder.getOpen") or []
        arrived_cust_orders = self._q("custorder.getArrived") or []
        to_order = self._q("order.getSuggestions") or {"rows": []}
        incoming_pos = self._q("order.getIncoming") or []
        open_receipts = self._q("receiving.getOpenReceipts") or []
        discrepancies = [
            d for d in (self._q("receiving.getDiscrepancies") or [])
            if not d.get("outcome") or d.get("status") != "resolved"
        ]
        provisional = self._q("ledger.getProvisional") or {"count": 0, "lots": []}
        dist_dir = self._q("distributor.getDirectory") or {}
        repeat_due = self._q("customer.getRepeatPreviews", {"onlyDue": True, "withinDays": 7}) or []
        expiring = self._q("inventory.getExpiring") or []
        returns = self._q("inventory.getReturns") or []

        draft_pos = [p for p in incoming_pos if p.get("status") == "draft"]
        placed_pos = [p for p in incoming_pos if p.get("status") == "placed"]
        to_order_rows = to_order.get("rows") or []
        out_of_stock_cnt = sum(1 for r in to_order_rows if "out" in (r.get("reasons") or []))

        return_eligible_cnt = 0
        expired_cnt = 0
        for b in expiring:
            if int(b.get("qty") or 0) <= 0:
                continue
            if b.get("status") == "expired":
                expired_cnt += 1
                continue
            try:
                days_left = (dt_date.fromisoformat(b["exp"][:10]) - today_d).days
            except ValueError:
                continue
            if days_left < 0:
                expired_cnt += 1
            elif days_left <= 90 and not b.get("returnStatus"):
                return_eligible_cnt += 1

        pending_return_claims = [
            r for r in returns
            if r.get("status") in ("prepared", "dispatched") or r.get("creditNoteStatus") in ("expected", "received")
        ]

        due_soon_bills = int(dist_dir.get("dueSoonBillCount") or 0)
        overdue_bills = int(dist_dir.get("overdueBillCount") or 0)
        net_owed = int(dist_dir.get("totalNetOwed") or dist_dir.get("totalOwed") or 0)
        pending_cns = int(dist_dir.get("totalPendingCns") or 0)
        recon = st.get("reconciliation") or {}
        variance = int(recon.get("variance") or 0)

        actions: list[dict] = []
        if cold.get("state") == "excursion":
            actions.append({
                "id": "cold-excursion",
                "priority": "high",
                "category": "Cold Chain",
                "title": "Cold-chain temperature excursion needs disposition",
                "detail": "Hold or dispose affected cold-storage stock before opening the shop.",
                "route": "day",
                "actionLabel": "Resolve on Day screen",
            })
        if recon and recon.get("status") in ("reconciled", "closed") and variance != 0:
            sign = "+" if variance > 0 else "-"
            actions.append({
                "id": "cash-variance",
                "priority": "high",
                "category": "Cash Drawer",
                "title": f"Cash drawer variance of {sign}\u20b9{abs(variance) / 100:.2f}",
                "detail": "Recorded from physical count without modifying sales transactions.",
                "route": "day",
                "actionLabel": "Review cash count",
            })
        if open_receipts or discrepancies or int(provisional.get("count") or 0) > 0:
            parts = []
            if open_receipts:
                parts.append(f"{len(open_receipts)} open bill check(s)")
            if discrepancies:
                parts.append(f"{len(discrepancies)} delivery discrepancy(ies)")
            if int(provisional.get("count") or 0) > 0:
                parts.append(f"{provisional['count']} provisional lot(s)")
            actions.append({
                "id": "receiving-tasks",
                "priority": "high",
                "category": "Receiving",
                "title": "Supplier deliveries & discrepancies need verification",
                "detail": " \u00b7 ".join(parts),
                "route": "receiving",
                "actionLabel": "Open Receiving",
            })
        if open_cust_reqs or arrived_cust_orders:
            parts = []
            if open_cust_reqs:
                parts.append(f"{len(open_cust_reqs)} pending request(s) to order")
            if arrived_cust_orders:
                parts.append(f"{len(arrived_cust_orders)} arrived order(s) waiting for pickup")
            actions.append({
                "id": "customer-requests",
                "priority": "high" if open_cust_reqs else "medium",
                "category": "Customer Orders",
                "title": "Customer medicine requests need attention",
                "detail": " \u00b7 ".join(parts),
                "route": "buying",
                "actionLabel": "Review in Buying",
            })
        if to_order_rows:
            actions.append({
                "id": "replenishment",
                "priority": "high" if out_of_stock_cnt > 0 else "medium",
                "category": "Replenishment",
                "title": f"{len(to_order_rows)} medicine(s) recommended for replenishment",
                "detail": f"{out_of_stock_cnt} out of stock \u00b7 {to_order.get('fastCount', 0)} fast selling",
                "route": "buying",
                "actionLabel": "Prepare order",
            })
        if draft_pos or placed_pos:
            actions.append({
                "id": "purchase-orders",
                "priority": "medium",
                "category": "Purchase Orders",
                "title": f"{len(draft_pos)} draft order(s) & {len(placed_pos)} sent order(s) awaiting delivery",
                "detail": "Review draft orders before sending or match incoming deliveries.",
                "route": "buying",
                "actionLabel": "Open Buying",
            })
        if overdue_bills > 0 or due_soon_bills > 0 or pending_cns > 0:
            parts = []
            if overdue_bills:
                parts.append(f"{overdue_bills} overdue bill(s)")
            if due_soon_bills:
                parts.append(f"{due_soon_bills} due within 7 days")
            if pending_cns > 0:
                parts.append(f"\u20b9{pending_cns / 100:.2f} in pending credit claims")
            actions.append({
                "id": "supplier-bills",
                "priority": "high" if overdue_bills > 0 else "medium",
                "category": "Supplier Accounts",
                "title": "Supplier bills & credit claims need review",
                "detail": " \u00b7 ".join(parts),
                "route": "distributors",
                "actionLabel": "Supplier accounts",
            })
        if return_eligible_cnt > 0 or expired_cnt > 0 or pending_return_claims:
            parts = []
            if return_eligible_cnt:
                parts.append(f"{return_eligible_cnt} batch(es) in 90d return window")
            if expired_cnt:
                parts.append(f"{expired_cnt} expired batch(es) to dispose")
            if pending_return_claims:
                parts.append(f"{len(pending_return_claims)} return claim(s) in flight")
            actions.append({
                "id": "expiry-returns",
                "priority": "high" if expired_cnt > 0 else "medium",
                "category": "Expiry & Returns",
                "title": "Near-expiry batches & supplier returns",
                "detail": " \u00b7 ".join(parts),
                "route": "returns",
                "actionLabel": "Open Returns",
            })
        if repeat_due:
            names = ", ".join(r["customerName"] for r in repeat_due[:3])
            actions.append({
                "id": "repeat-customers",
                "priority": "medium",
                "category": "Repeat Customers",
                "title": f"{len(repeat_due)} repeat-customer refill review(s) expected soon",
                "detail": f"Review previous order reference for {names} (never auto-ordered).",
                "route": "customers",
                "actionLabel": "Review Customers",
            })
        if counters:
            actions.append({
                "id": "open-counters",
                "priority": "medium",
                "category": "Counter Drafts",
                "title": f"{len(counters)} unsettled sale draft(s) open at the counter",
                "detail": "Complete or void parked counter drafts before closing.",
                "route": "billing",
                "actionLabel": "Go to Counter",
            })

        return {
            "date": today_str,
            "dayState": st.get("dayState", "none"),
            "coldOk": cold.get("state") != "excursion",
            "coldState": cold.get("state", "intact"),
            "salesTotal": int(daybook.get("total") or 0),
            "salesCount": int(daybook.get("count") or 0),
            "salesByMethod": daybook.get("byMethod") or {},
            "cashVariance": variance,
            "openCounterDraftCount": len(counters),
            "openCustomerRequestCount": len(open_cust_reqs),
            "arrivedCustomerOrderCount": len(arrived_cust_orders),
            "replenishmentCount": len(to_order_rows),
            "outOfStockCount": out_of_stock_cnt,
            "draftPoCount": len(draft_pos),
            "placedPoCount": len(placed_pos),
            "openReceiptCount": len(open_receipts),
            "discrepancyCount": len(discrepancies),
            "provisionalLotCount": int(provisional.get("count") or 0),
            "dueSoonBillCount": due_soon_bills,
            "overdueBillCount": overdue_bills,
            "totalSupplierNetOwed": net_owed,
            "pendingCreditNoteTotal": pending_cns,
            "repeatDueCustomerCount": len(repeat_due),
            "returnEligibleBatchCount": return_eligible_cnt,
            "expiredBatchCount": expired_cnt,
            "pendingReturnClaimCount": len(pending_return_claims),
            "actionItems": actions,
            "nextDayActions": [a for a in actions if a["id"] != "cash-variance"],
        }

