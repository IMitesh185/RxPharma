"""Customer & Udhar completion (M7 / E23 Credit Account · E24 Credit Entry, Ch17).

Udhar is a running receivable, not a shoebox of chits. Charges (`UdharExtended`)
raise the balance; repayments (`UdharSettled`) and forgiveness (`BadDebtMarked`)
lower it, consuming the **oldest** charges first (FIFO) so ageing stays honest.
Reminders are private and dignified: opt-in enforced at send, and a no-phone
customer is routed to "remind in person" — the courier is skipped, not faked
(O-16). Two aggregate streams: `customer` (identity/consent) and `customer_udhar`
(the money movements).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m7 import (
    CustomerUpsertInput,
    ReceivableView,
    UdharBadDebtInput,
    UdharChargeInput,
    UdharRemindInput,
    UdharSettleInput,
)
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.event_store import EventRow, EventStore, NewEvent

_CUSTOMER = "customer"
_UDHAR = "customer_udhar"


# --------------------------------------------------------------------------- #
# Folds                                                                          #
# --------------------------------------------------------------------------- #

@dataclass
class CustomerState:
    exists: bool = False
    name: str | None = None
    phone: str | None = None          # None = verified no-phone (O-16)
    opt_in: bool = False
    is_patient: bool = False


def fold_customer(events: list[EventRow]) -> CustomerState:
    st = CustomerState()
    for ev in events:
        if ev.type == "CustomerUpserted":
            p = json.loads(ev.payload)
            st.exists = True
            st.name = p.get("name")
            st.phone = p.get("phone")
            st.opt_in = bool(p.get("remindOptIn", False))
            st.is_patient = bool(p.get("isPatient", False))
    return st


def current_balance(events: list[EventRow]) -> int:
    """Running receivable = Σ charges − Σ repayments − Σ write-offs."""
    bal = 0
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "UdharExtended":
            bal += p["amount"]
        elif ev.type in ("UdharSettled", "BadDebtMarked"):
            bal -= p["amount"]
    return bal


@dataclass
class Ageing:
    b0_30: int = 0
    b31_60: int = 0
    b60plus: int = 0
    oldest_days: int = 0
    charges: list[list] = field(default_factory=list)  # [[date, remaining], ...]


def fold_ageing(events: list[EventRow], today: str) -> Ageing:
    """FIFO-allocate repayments/write-offs against the oldest open charges, then
    bucket what remains by age (0–30 / 31–60 / 60+)."""
    charges: list[list] = []  # chronological (append order = seq order)
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "UdharExtended":
            charges.append([p.get("at") or ev.wall[:10], p["amount"]])
        elif ev.type in ("UdharSettled", "BadDebtMarked"):
            pay = p["amount"]
            for c in charges:
                if pay <= 0:
                    break
                take = min(c[1], pay)
                c[1] -= take
                pay -= take
    ag = Ageing(charges=[c for c in charges if c[1] > 0])
    today_d = date.fromisoformat(today)
    for opened, rem in ag.charges:
        age = (today_d - date.fromisoformat(opened)).days
        ag.oldest_days = max(ag.oldest_days, age)
        if age <= 30:
            ag.b0_30 += rem
        elif age <= 60:
            ag.b31_60 += rem
        else:
            ag.b60plus += rem
    return ag


# --------------------------------------------------------------------------- #
# Command handlers                                                               #
# --------------------------------------------------------------------------- #

class CustomerUpsertHandler:
    name = "customer.upsert"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = CustomerUpsertInput(**payload)
        # the first 12 hex digits of a uuid7 are only its millisecond clock: two customers made in the same
        # millisecond would share an id and the second would overwrite the first, so the random part is used too
        cid = data.customerId or f"cust-{ctx.idgen.uuid7().replace('-', '')[:24]}"
        ev = NewEvent(_CUSTOMER, cid, "CustomerUpserted", {
            "customerId": cid, "name": data.name, "phone": data.phone,
            "address": data.address, "isPatient": data.isPatient,
            "remindOptIn": data.remindOptIn, "doctorId": data.doctorId,
        })
        return HandlerResult(events=[ev], result={"customerId": cid})


def _require_account(ctx: HandlerContext, customer_id: str) -> CustomerState:
    st = fold_customer(ctx.load(_CUSTOMER, customer_id))
    if not st.exists:
        raise DomainRejection(ErrorCode.NO_ACCOUNT, "udhar", "no such customer account")
    return st


class UdharExtendHandler:
    """`udhar.extend` / `udhar.record` — a charge on the book (also the settle knot)."""
    name = "udhar.extend"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = UdharChargeInput(**payload)
        _require_account(ctx, data.customerId)
        balance = current_balance(ctx.load(_UDHAR, data.customerId)) + data.amount
        p = {"customerId": data.customerId, "amount": data.amount, "balance": balance}
        if data.reason:
            p["reason"] = data.reason
        if data.at:
            p["at"] = data.at
        return HandlerResult(events=[NewEvent(_UDHAR, data.customerId, "UdharExtended", p)],
                             result={"balance": balance})


class UdharRecordHandler(UdharExtendHandler):
    """Alias command `udhar.record` (charge with a reason) — same effect."""
    name = "udhar.record"


class UdharSettleHandler:
    name = "udhar.settle"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = UdharSettleInput(**payload)
        _require_account(ctx, data.customerId)
        pre = current_balance(ctx.load(_UDHAR, data.customerId))
        if data.amount > pre:
            raise DomainRejection(ErrorCode.INVALID_AMOUNT, "udhar.settle",
                                  "cannot repay more than the outstanding balance")
        balance = pre - data.amount
        return HandlerResult(events=[NewEvent(_UDHAR, data.customerId, "UdharSettled", {
            "customerId": data.customerId, "amount": data.amount, "balance": balance,
        })], result={"balance": balance})


class UdharBadDebtHandler:
    name = "udhar.markBadDebt"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = UdharBadDebtInput(**payload)
        _require_account(ctx, data.customerId)
        pre = current_balance(ctx.load(_UDHAR, data.customerId))
        if data.amount > pre:
            raise DomainRejection(ErrorCode.INVALID_AMOUNT, "udhar.markBadDebt",
                                  "cannot write off more than the outstanding balance")
        balance = pre - data.amount
        return HandlerResult(events=[NewEvent(_UDHAR, data.customerId, "BadDebtMarked", {
            "customerId": data.customerId, "amount": data.amount, "balance": balance,
        })], result={"balance": balance})


class UdharRemindHandler:
    """`udhar.remind` — private, dignified, opt-in; skipped honestly for no-phone (O-16)."""
    name = "udhar.remind"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = UdharRemindInput(**payload)
        cust = _require_account(ctx, data.customerId)
        bal = current_balance(ctx.load(_UDHAR, data.customerId))
        if cust.phone is None:
            outcome, phone, body = "in_person", None, ""      # no-phone -> remind in person
        elif not cust.opt_in:
            outcome, phone, body = "not_opted_in", None, ""    # has phone, no consent -> no send
        else:
            outcome, phone = "queued", cust.phone
            body = (f"Namaste{(' ' + cust.name) if cust.name else ''}, a private note from RxPharma: "
                    f"your pending balance is Rs {bal / 100:.2f}. Please pay at your convenience. Dhanyavaad.")
        ev = NewEvent(_UDHAR, data.customerId, "UdharReminded", {
            "customerId": data.customerId, "outcome": outcome, "phone": phone, "body": body,
            "kind": "udhar", "amount": bal,
        })
        return HandlerResult(events=[ev], result={"outcome": outcome})


# --------------------------------------------------------------------------- #
# Queries                                                                        #
# --------------------------------------------------------------------------- #

class GetReceivablesQuery:
    """`customer.getReceivables` — who owes, how much, how old (W7). Ageing is a
    reconstruction of the credit events, not a stored number."""
    name = "customer.getReceivables"

    def read(self, params: dict, session) -> list[dict]:  # noqa: ANN001
        from .projectors import CustUdharRow
        from sqlalchemy import select

        # today from the newest event's wall clock (deterministic in tests)
        today = session.execute(select(EventRow.wall).order_by(EventRow.hlc.desc())).scalars().first()
        today = (today or date.today().isoformat())[:10]

        rows = list(session.execute(select(CustUdharRow)).scalars())
        out: list[dict] = []
        for r in rows:
            if r.balance <= 0:
                continue
            ag = fold_ageing(EventStore.stream(session, _UDHAR, r.customer_id), today)
            out.append(ReceivableView(
                customerId=r.customer_id, name=r.name, phone=r.phone, optIn=r.opt_in,
                balance=r.balance, bucket0_30=ag.b0_30, bucket31_60=ag.b31_60,
                bucket60plus=ag.b60plus, oldestDays=ag.oldest_days,
            ).model_dump())
        out.sort(key=lambda d: d["oldestDays"], reverse=True)
        return out
