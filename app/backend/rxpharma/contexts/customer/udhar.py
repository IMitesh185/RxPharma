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
    CreditApprovalDecideInput,
    CreditApprovalRequestInput,
    CreditReviewMarkInput,
    CustomerUpsertInput,
    HouseholdMemberInput,
    HouseholdMemberRemoveInput,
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


def fold_member_balances(
    events: list[EventRow],
    primary_name: str,
    member_names: list[str] | tuple[str, ...] = (),
) -> dict[str, int]:
    """Fold per-member Udhaar balances while supporting household-level FIFO
    repayments (when a repayment has no memberName, it clears oldest charges across
    the household). Sum of returned balances == current_balance(events)."""
    from ...kernel.names import party_key

    primary_key = party_key(primary_name or "") or "__self__"
    known = {primary_key}
    for mn in member_names:
        mk = party_key(mn or "")
        if mk:
            known.add(mk)

    charges: list[list] = []  # [owner_key, remaining_amount]
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "UdharExtended":
            who_raw = (p.get("buyerName") or "").strip()
            wkey = party_key(who_raw) if who_raw else primary_key
            if wkey not in known:
                wkey = primary_key
            charges.append([wkey, int(p["amount"])])
        elif ev.type in ("UdharSettled", "BadDebtMarked"):
            pay = int(p["amount"])
            target_raw = (p.get("memberName") or "").strip()
            tkey = party_key(target_raw) if target_raw else ""
            if tkey:
                for c in charges:
                    if pay <= 0:
                        break
                    if c[0] == tkey and c[1] > 0:
                        take = min(c[1], pay)
                        c[1] -= take
                        pay -= take
            for c in charges:
                if pay <= 0:
                    break
                if c[1] > 0:
                    take = min(c[1], pay)
                    c[1] -= take
                    pay -= take

    out: dict[str, int] = {k: 0 for k in known}
    for owner_key, rem in charges:
        if rem > 0:
            out[owner_key] = out.get(owner_key, 0) + rem
    return out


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
        from ...kernel.names import party_key
        data = CustomerUpsertInput(**payload)
        # the first 12 hex digits of a uuid7 are only its millisecond clock: two customers made in the same
        # millisecond would share an id and the second would overwrite the first, so the random part is used too
        cid = data.customerId or f"cust-{ctx.idgen.uuid7().replace('-', '')[:24]}"
        doctor_id = data.doctorId
        doctor_name = (data.doctorName or "").strip() or None
        if doctor_name and not doctor_id:
            dkey = party_key(doctor_name)
            for doc in (ctx.query("doctor.list", {}) or []):
                if party_key(doc.get("name") or "") == dkey:
                    doctor_id = doc["doctorId"]
                    doctor_name = doc["name"]
                    break
        ev = NewEvent(_CUSTOMER, cid, "CustomerUpserted", {
            "customerId": cid, "name": data.name, "phone": data.phone,
            "address": data.address, "isPatient": data.isPatient,
            "remindOptIn": data.remindOptIn, "doctorId": doctor_id,
            "doctorName": doctor_name,
            "accountType": data.accountType, "creditMode": data.creditMode,
            "softWarningAmount": data.softWarningAmount,
            "allowWhenOwnerAway": data.allowWhenOwnerAway,
            "ownerGuidance": data.ownerGuidance.strip(),
        })
        return HandlerResult(events=[ev], result={"customerId": cid})


class UpsertHouseholdMemberHandler:
    name = "customer.upsertHouseholdMember"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = HouseholdMemberInput(**(payload or {}))
        _require_account(ctx, data.primaryCustomerId)
        from sqlalchemy import select
        from ...kernel.names import party_key
        from .projectors import CustUdharRow
        mkey = party_key(data.name)
        mphone = "".join(ch for ch in (data.phone or "") if ch.isdigit())
        for existing in ctx.session.execute(
            select(CustUdharRow).where(CustUdharRow.customer_id != data.primaryCustomerId)
        ).scalars():
            ephone = "".join(ch for ch in (existing.phone or "") if ch.isdigit())
            if (mkey and party_key(existing.name or "") == mkey) or (mphone and ephone and mphone == ephone):
                raise DomainRejection(
                    ErrorCode.VALIDATION_FAILED,
                    "customer.already_exists",
                    f"{existing.name} already has their own customer account — open or link their account directly instead of adding as a dependent relative.",
                )
        mid = data.memberId or f"mem-{ctx.idgen.uuid7().replace('-', '')[:20]}"
        ev = NewEvent(_CUSTOMER, data.primaryCustomerId, "HouseholdMemberUpserted", {
            "memberId": mid, "primaryCustomerId": data.primaryCustomerId,
            "name": data.name.strip(), "relation": data.relation.strip() or "family",
            "phone": (data.phone or "").strip() or None,
            "canBuyOnCredit": data.canBuyOnCredit, "canCollect": data.canCollect,
            "isBeneficiary": data.isBeneficiary,
        })
        return HandlerResult(events=[ev], result={"memberId": mid})


class RemoveHouseholdMemberHandler:
    name = "customer.removeHouseholdMember"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = HouseholdMemberRemoveInput(**(payload or {}))
        _require_account(ctx, data.primaryCustomerId)
        ev = NewEvent(_CUSTOMER, data.primaryCustomerId, "HouseholdMemberRemoved", {
            "memberId": data.memberId, "primaryCustomerId": data.primaryCustomerId,
        })
        return HandlerResult(events=[ev], result={"ok": True})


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
        p: dict = {"customerId": data.customerId, "amount": data.amount, "balance": balance}
        if data.reason:
            p["reason"] = data.reason
        if data.at:
            p["at"] = data.at
        if data.buyerName.strip():
            p["buyerName"] = data.buyerName.strip()
        if data.memberId.strip():
            p["memberId"] = data.memberId.strip()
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
        p: dict = {"customerId": data.customerId, "amount": data.amount, "balance": balance, "method": data.method or "cash"}
        if data.paidBy.strip():
            p["paidBy"] = data.paidBy.strip()
        if data.note.strip():
            p["note"] = data.note.strip()
        if data.memberName.strip():
            p["memberName"] = data.memberName.strip()
        if data.memberId.strip():
            p["memberId"] = data.memberId.strip()
        return HandlerResult(events=[NewEvent(_UDHAR, data.customerId, "UdharSettled", p)], result={"balance": balance})


class UdharBadDebtHandler:
    name = "udhar.markBadDebt"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        shop = ctx.query("admin.getShopState", {}) or {}
        if shop.get("operatorRole") == "staff" and not shop.get("ownerPresent"):
            raise DomainRejection(ErrorCode.PERMISSION_DENIED, "udhar.badDebt",
                                  "Only the owner can write off Udhaar as bad debt.")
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
                creditMode=r.credit_mode or "open",
                softWarningAmount=int(r.soft_warning_amount or 0),
                ownerGuidance=r.owner_guidance or "",
            ).model_dump())
        out.sort(key=lambda d: d["oldestDays"], reverse=True)
        return out


class RequestCreditApprovalHandler:
    """`udhar.requestApproval` — when an owner_only customer visits while owner is Away,
    queue a private WhatsApp Yes/No approval request to the owner/lead pharmacist."""
    name = "udhar.requestApproval"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        from .projectors import CustUdharRow
        data = CreditApprovalRequestInput(**(payload or {}))
        cust_st = _require_account(ctx, data.customerId)
        row = ctx.session.get(CustUdharRow, data.customerId)
        bal = row.balance if row else current_balance(ctx.load(_UDHAR, data.customerId))
        today = ctx.clock.wall_iso()[:10]
        oldest = fold_ageing(ctx.load(_UDHAR, data.customerId), today).oldest_days if bal > 0 else 0
        shop = ctx.query("admin.getShopState", {}) or {}
        owner_phone = (shop.get("ownerPhone") or "").strip() or None
        staff_name = shop.get("operatorName") or "Staff"
        aid = f"appr-{ctx.idgen.uuid7().replace('-', '')[:18]}"
        cname = cust_st.name or data.customerId
        body = (f"RxPharma Approval Needed: {cname}"
                + (f" (buyer: {data.buyerName})" if data.buyerName else "")
                + f" asks for Rs {data.amount / 100:.2f} Udhaar. "
                + f"Current balance: Rs {bal / 100:.2f}"
                + (f" ({oldest}d old)" if oldest > 0 else "")
                + f". Requested by {staff_name}. Reply YES or NO.")
        ev = NewEvent(_UDHAR, data.customerId, "CreditApprovalRequested", {
            "approvalId": aid, "customerId": data.customerId, "customerName": cname,
            "saleId": data.saleId, "amount": data.amount, "balanceBefore": bal,
            "oldestDays": oldest, "buyerName": data.buyerName.strip(), "staffName": staff_name,
            "note": data.note.strip(), "phone": owner_phone,
            "outcome": "queued" if owner_phone else "in_app",
            "kind": "approval", "body": body,
        })
        return HandlerResult(events=[ev], result={
            "approvalId": aid, "outcome": "queued" if owner_phone else "in_app", "ownerPhone": owner_phone,
        })


class DecideCreditApprovalHandler:
    name = "udhar.decideApproval"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        from .projectors import CustCreditReviewRow
        data = CreditApprovalDecideInput(**(payload or {}))
        row = ctx.session.get(CustCreditReviewRow, data.approvalId)
        if row is None or row.kind != "approval":
            raise DomainRejection(ErrorCode.NOT_FOUND, "approval", "approval request not found")
        ev = NewEvent(_UDHAR, row.customer_id, "CreditApprovalDecided", {
            "approvalId": data.approvalId, "customerId": row.customer_id,
            "decision": data.decision, "note": data.note.strip(),
        })
        return HandlerResult(events=[ev], result={"approvalId": data.approvalId, "decision": data.decision})


class MarkCreditReviewedHandler:
    name = "udhar.markReviewed"
    context = "customer"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        from .projectors import CustCreditReviewRow
        data = CreditReviewMarkInput(**(payload or {}))
        row = ctx.session.get(CustCreditReviewRow, data.reviewId)
        if row is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "review", "review item not found")
        ev = NewEvent(_UDHAR, row.customer_id, "CreditReviewResolved", {
            "reviewId": data.reviewId, "ownerNote": data.ownerNote.strip(),
        })
        return HandlerResult(events=[ev], result={"ok": True})


class GetCreditReviewQueueQuery:
    name = "udhar.getReviewQueue"

    def read(self, params: dict, session) -> list[dict]:  # noqa: ANN001
        from .projectors import CustCreditReviewRow
        from sqlalchemy import select
        stmt = select(CustCreditReviewRow)
        if not params.get("includeResolved"):
            stmt = stmt.where(CustCreditReviewRow.status == "pending")
        rows = session.execute(stmt.order_by(CustCreditReviewRow.created_at.desc()).limit(100)).scalars()
        return [{
            "reviewId": r.review_id, "kind": r.kind, "customerId": r.customer_id,
            "customerName": r.customer_name, "saleId": r.sale_id, "billNo": r.bill_no,
            "amount": r.amount, "balanceBefore": r.balance_before, "balanceAfter": r.balance_after,
            "oldestDays": r.oldest_days, "buyerName": r.buyer_name, "staffName": r.staff_name,
            "reason": r.reason, "status": r.status, "ownerNote": r.owner_note,
            "createdAt": r.created_at, "decidedAt": r.decided_at,
        } for r in rows]


class GetHouseholdQuery:
    name = "customer.getHousehold"

    def read(self, params: dict, session) -> list[dict]:  # noqa: ANN001
        from .projectors import CustHouseholdMemberRow
        from sqlalchemy import select
        cid = params.get("customerId")
        stmt = select(CustHouseholdMemberRow)
        if cid:
            stmt = stmt.where(CustHouseholdMemberRow.primary_customer_id == cid)
        rows = session.execute(stmt.order_by(CustHouseholdMemberRow.name)).scalars()
        return [{
            "memberId": m.member_id, "primaryCustomerId": m.primary_customer_id,
            "name": m.name, "relation": m.relation, "phone": m.phone,
            "canBuyOnCredit": bool(m.can_buy_on_credit),
            "canCollect": bool(m.can_collect),
            "isBeneficiary": bool(m.is_beneficiary),
        } for m in rows]


class GetFamilyDetailsQuery:
    """`customer.getFamilyDetails {customerId}` — family members with relation and
    individual Udhaar balance, plus household total (settleable per-member or at
    household level)."""
    name = "customer.getFamilyDetails"

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def read(self, params: dict, session) -> dict | None:  # noqa: ANN001
        from sqlalchemy import select
        from ...contracts.envelopes import Query
        from ...kernel.names import party_key
        from .projectors import CustHouseholdMemberRow, CustUdharRow, building_name

        cid = str(params.get("customerId") or "").strip()
        if not cid:
            return None
        cust = session.get(CustUdharRow, cid)
        if cust is None:
            return None
        hh_rows = list(session.execute(
            select(CustHouseholdMemberRow)
            .where(CustHouseholdMemberRow.primary_customer_id == cid)
            .order_by(CustHouseholdMemberRow.name)
        ).scalars())
        primary_name = cust.name or cust.customer_id
        events = EventStore.stream(session, _UDHAR, cid)
        balances = fold_member_balances(events, primary_name, [m.name for m in hh_rows])
        primary_key = party_key(primary_name) or "__self__"

        doc_name = cust.doctor_name or ""
        if not doc_name and cust.doctor_id:
            doctors = self._qb.dispatch(Query(name="doctor.list", params={})).data or []
            doc = next((d for d in doctors if d.get("doctorId") == cust.doctor_id), None)
            doc_name = (doc or {}).get("name") or ""

        members = [{
            "memberId": "self",
            "name": primary_name,
            "relation": "Self",
            "isSelf": True,
            "udhaar": balances.get(primary_key, 0),
            "phone": cust.phone,
            "canBuyOnCredit": True,
            "canCollect": True,
        }]
        for m in hh_rows:
            mkey = party_key(m.name)
            members.append({
                "memberId": m.member_id,
                "name": m.name,
                "relation": m.relation or "Family",
                "isSelf": False,
                "udhaar": balances.get(mkey, 0),
                "phone": m.phone,
                "canBuyOnCredit": bool(m.can_buy_on_credit),
                "canCollect": bool(m.can_collect),
            })

        return {
            "customerId": cust.customer_id,
            "customerName": primary_name,
            "phone": cust.phone,
            "address": cust.address,
            "buildingName": building_name(cust.address),
            "doctorId": cust.doctor_id,
            "doctorName": doc_name,
            "totalUdhaar": int(cust.balance or 0),
            "members": members,
        }
