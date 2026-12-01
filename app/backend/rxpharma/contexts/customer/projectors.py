"""Customer & Udhar (M1: settle target only, per Build Plan). The udhar balance
moves when Billing emits `UdharExtended` in the four-knots settle. Full module
(reminders, ageing, dignity) lands in M7.
"""
from __future__ import annotations

from datetime import date, timedelta
import json

from sqlalchemy import Boolean, Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.envelopes import Query
from ...contracts.m1 import CustomerView
from ...contracts.m7 import CustomerListView
from ...kernel.db import Base
from ...kernel.event_store import EventRow, EventStore
from ...kernel.names import party_key



class CustUdharRow(Base):
    __tablename__ = "cust_udhar"

    customer_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str | None] = mapped_column(String, nullable=True)
    phone: Mapped[str | None] = mapped_column(String, nullable=True)  # null = verified no-phone (O-16)
    address: Mapped[str | None] = mapped_column(String, nullable=True)
    is_patient: Mapped[bool] = mapped_column(default=False)
    doctor_id: Mapped[str | None] = mapped_column(String, nullable=True)  # doctor they usually visit
    doctor_name: Mapped[str | None] = mapped_column(String, nullable=True)  # free-text doctor name
    opt_in: Mapped[bool] = mapped_column(default=False)               # WhatsApp reminder consent
    balance: Mapped[int] = mapped_column(Integer, default=0)
    account_type: Mapped[str] = mapped_column(String, default="individual")      # individual | shared_household
    credit_mode: Mapped[str] = mapped_column(String, default="open")             # open | soft_warn | owner_only
    soft_warning_amount: Mapped[int] = mapped_column(Integer, default=0)
    allow_when_owner_away: Mapped[bool] = mapped_column(Boolean, default=True)
    owner_guidance: Mapped[str] = mapped_column(String, default="")


class CustHouseholdMemberRow(Base):
    """Explicitly registered household members linked to one primary customer account.
    Family relationships never auto-create duplicate customer rows or imply shared credit."""
    __tablename__ = "cust_household_members"

    member_id: Mapped[str] = mapped_column(String, primary_key=True)
    primary_customer_id: Mapped[str] = mapped_column(String, index=True)
    name: Mapped[str] = mapped_column(String, index=True)
    relation: Mapped[str] = mapped_column(String, default="family")
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    can_buy_on_credit: Mapped[bool] = mapped_column(Boolean, default=True)
    can_collect: Mapped[bool] = mapped_column(Boolean, default=True)
    is_beneficiary: Mapped[bool] = mapped_column(Boolean, default=True)


class CustCreditReviewRow(Base):
    """Owner review queue for delegated/soft-warning credit decisions and async
    WhatsApp Yes/No approvals on owner_only accounts."""
    __tablename__ = "cust_credit_reviews"

    review_id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String, default="review")       # review | approval
    customer_id: Mapped[str] = mapped_column(String, index=True)
    customer_name: Mapped[str] = mapped_column(String, default="")
    sale_id: Mapped[str] = mapped_column(String, default="")
    bill_no: Mapped[str] = mapped_column(String, default="")
    amount: Mapped[int] = mapped_column(Integer, default=0)
    balance_before: Mapped[int] = mapped_column(Integer, default=0)
    balance_after: Mapped[int] = mapped_column(Integer, default=0)
    oldest_days: Mapped[int] = mapped_column(Integer, default=0)
    buyer_name: Mapped[str] = mapped_column(String, default="")
    staff_name: Mapped[str] = mapped_column(String, default="")
    reason: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="pending")    # pending | approved | declined | reviewed
    owner_note: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[str] = mapped_column(String, default="")
    decided_at: Mapped[str] = mapped_column(String, default="")


class CustomerProjector:
    name = "cust_udhar"
    context = "customer"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("CustomerUpserted", "UdharExtended", "UdharSettled", "BadDebtMarked")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        cid = p["customerId"]
        row = session.get(CustUdharRow, cid)
        if ev.type == "CustomerUpserted":
            if row is None:
                session.add(CustUdharRow(
                    customer_id=cid, name=p.get("name"), phone=p.get("phone"),
                    address=p.get("address"), is_patient=bool(p.get("isPatient", False)),
                    doctor_id=p.get("doctorId"), doctor_name=p.get("doctorName"),
                    opt_in=bool(p.get("remindOptIn", False)), balance=0,
                    account_type=p.get("accountType", "individual") or "individual",
                    credit_mode=p.get("creditMode", "open") or "open",
                    soft_warning_amount=int(p.get("softWarningAmount") or 0),
                    allow_when_owner_away=bool(p.get("allowWhenOwnerAway", True)),
                    owner_guidance=p.get("ownerGuidance", "") or "",
                ))
            else:
                row.name = p.get("name")
                row.phone = p.get("phone")
                row.address = p.get("address")
                row.is_patient = bool(p.get("isPatient", False))
                row.doctor_id = p.get("doctorId")
                if "doctorName" in p:
                    row.doctor_name = p.get("doctorName")
                row.opt_in = bool(p.get("remindOptIn", False))
                if "accountType" in p:
                    row.account_type = p.get("accountType") or "individual"
                if "creditMode" in p:
                    row.credit_mode = p.get("creditMode") or "open"
                if "softWarningAmount" in p:
                    row.soft_warning_amount = int(p.get("softWarningAmount") or 0)
                if "allowWhenOwnerAway" in p:
                    row.allow_when_owner_away = bool(p.get("allowWhenOwnerAway", True))
                if "ownerGuidance" in p:
                    row.owner_guidance = p.get("ownerGuidance") or ""
        else:  # UdharExtended | UdharSettled | BadDebtMarked all carry the authoritative balance
            if row is None:
                session.add(CustUdharRow(customer_id=cid, balance=p["balance"]))
            else:
                row.balance = p["balance"]

    def reset(self, session: Session) -> None:
        session.execute(delete(CustUdharRow))


class CustomerGetQuery:
    name = "customer.get"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(CustUdharRow, params["id"])
        if row is None:
            return None
        return CustomerView(
            customerId=row.customer_id, name=row.name, phone=row.phone,
            optIn=row.opt_in, udharBalance=row.balance,
        ).model_dump()


def _build_repeat_data(query_bus, session: Session, within_days: int = 7) -> dict[str, dict]:
    """Assemble each customer's settled sales, expected repeat review date, reference
    order lines (with current stock, incoming POs, and open requests), without
    ever automatically placing an order."""
    wall = session.query(EventRow.wall).order_by(EventRow.hlc.desc()).first()
    try:
        today_d = date.fromisoformat(wall[0][:10]) if wall and wall[0] else date.today()
    except ValueError:
        today_d = date.today()

    products = {
        p["productId"]: p
        for p in (query_bus.dispatch(Query(name="inventory.listProducts", params={})).data or [])
    }
    on_order: dict[str, int] = {}
    for po in (query_bus.dispatch(Query(name="order.getIncoming", params={})).data or []):
        for ln in po.get("lines", []):
            on_order[ln["medId"]] = on_order.get(ln["medId"], 0) + int(ln.get("qty", 0))
    arrived = query_bus.dispatch(Query(name="custorder.getArrived", params={})).data or []
    reserved_by_pid: dict[str, int] = {}
    for arr in arrived:
        if arr.get("medId"):
            reserved_by_pid[arr["medId"]] = reserved_by_pid.get(arr["medId"], 0) + int(arr.get("reservedUnits") or 0)
    open_orders = query_bus.dispatch(Query(name="custorder.getOpen", params={})).data or []

    batch_to_product: dict[str, str] = {}
    for ev in session.execute(select(EventRow).where(EventRow.type == "BatchLotReceived").order_by(EventRow.seq)).scalars():
        p = json.loads(ev.payload)
        if p.get("batchId"):
            batch_to_product[p["batchId"]] = p.get("productId", "")

    cust_rows = list(session.execute(select(CustUdharRow)).scalars())
    name_to_cid = {party_key(c.name or ""): c.customer_id for c in cust_rows if c.name}

    sales_by_cid: dict[str, list[dict]] = {}
    for ev in session.execute(select(EventRow).where(EventRow.type == "SaleSettled").order_by(EventRow.seq)).scalars():
        p = json.loads(ev.payload)
        cid = p.get("customerId") or ""
        if not cid:
            doc_name = (p.get("document") or {}).get("customerName") or ""
            cid = name_to_cid.get(party_key(doc_name), "")
        if not cid:
            continue
        sale_date = ev.wall[:10]
        rich_lines = []
        max_days_supply = 0
        for ln in p.get("lines", []):
            pid = batch_to_product.get(ln.get("batchId") or "", "")
            pr = products.get(pid, {})
            pack = max(int(pr.get("packSize") or 1), 1)
            qty = int(ln.get("qty") or 0)
            strips = -(-qty // pack) if pack > 1 else qty
            max_days_supply = max(max_days_supply, min(60, max(7, qty)))
            rich_lines.append({
                "medId": pid,
                "brand": pr.get("brand") or pid or "Medicine",
                "strength": pr.get("strength") or "",
                "form": pr.get("form") or "",
                "packSize": pack,
                "qty": qty,
                "strips": strips,
                "price": int(ln.get("price") or 0),
            })
        sales_by_cid.setdefault(cid, []).append({
            "saleId": p.get("saleId", ""),
            "billNo": p.get("billNo") or p.get("saleId", ""),
            "date": sale_date,
            "total": int(p.get("total") or 0),
            "estimatedSupplyDays": max_days_supply or 30,
            "lines": rich_lines,
        })

    requests_by_cid: dict[str, list[dict]] = {}
    for req in (open_orders + arrived):
        rcid = req.get("customerId") or name_to_cid.get(party_key(req.get("customerName") or ""), "")
        if rcid:
            requests_by_cid.setdefault(rcid, []).append(req)

    result: dict[str, dict] = {}
    for c in cust_rows:
        cid = c.customer_id
        csales = sales_by_cid.get(cid, [])
        creqs = requests_by_cid.get(cid, [])
        last_date = csales[-1]["date"] if csales else ""
        expected_date = ""
        days_until: int | None = None
        due_soon = False
        ref_items: list[dict] = []
        if csales:
            latest_sale = csales[-1]
            # If multiple distinct purchase dates exist, use the most recent interval; else use supply days (default 30d).
            distinct_dates = sorted({s["date"] for s in csales if s.get("date")})
            if len(distinct_dates) >= 2:
                try:
                    gap = (date.fromisoformat(distinct_dates[-1]) - date.fromisoformat(distinct_dates[-2])).days
                    cycle_days = max(7, min(90, gap))
                except ValueError:
                    cycle_days = latest_sale["estimatedSupplyDays"]
            else:
                cycle_days = latest_sale["estimatedSupplyDays"]
            try:
                exp_d = date.fromisoformat(last_date) + timedelta(days=cycle_days)
                expected_date = exp_d.isoformat()
                days_until = (exp_d - today_d).days
                due_soon = -7 <= days_until <= within_days
            except ValueError:
                pass
            by_med: dict[str, dict] = {}
            for ln in latest_sale["lines"]:
                mid = ln["medId"]
                if not mid:
                    continue
                pr = products.get(mid, {})
                on_h = int(pr.get("onHand") or 0)
                res_u = reserved_by_pid.get(mid, 0)
                usable = max(0, on_h - res_u)
                oo = on_order.get(mid, 0)
                open_req_qty = sum(int(r.get("qty") or 0) for r in creqs if r.get("medId") == mid and r.get("status") in ("open", "ordered"))
                by_med[mid] = {
                    "medId": mid,
                    "brand": ln["brand"],
                    "strength": ln["strength"],
                    "form": ln["form"],
                    "packSize": ln["packSize"],
                    "lastQty": ln["qty"],
                    "lastStrips": ln["strips"],
                    "onHand": on_h,
                    "usableOnHand": usable,
                    "onOrder": oo,
                    "openRequestQty": open_req_qty,
                }
            ref_items = list(by_med.values())

        result[cid] = {
            "customerId": cid,
            "customerName": c.name or cid,
            "phone": c.phone,
            "purchaseCount": len(csales),
            "lastPurchaseDate": last_date,
            "lastBillNo": csales[-1]["billNo"] if csales else "",
            "expectedReviewDate": expected_date,
            "daysUntilReview": days_until,
            "repeatDueSoon": due_soon,
            "referenceItems": ref_items,
            "previousOrders": list(reversed(csales[-5:])),
            "openRequests": creqs,
            "isRecommendationOnly": True,
        }
    return result


class CustomerListQuery:
    """`customer.list` — the Customers directory: every customer with contact,
    outstanding udhar, doctor, and repeat-order / request status."""
    name = "customer.list"

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def read(self, params: dict, session: Session) -> list[dict]:
        doctors = {
            d["doctorId"]: d
            for d in self._qb.dispatch(Query(name="doctor.list", params={})).data
        }
        repeat_map = _build_repeat_data(self._qb, session)
        hh_counts: dict[str, int] = {}
        for m in session.execute(select(CustHouseholdMemberRow)).scalars():
            hh_counts[m.primary_customer_id] = hh_counts.get(m.primary_customer_id, 0) + 1
        rows = session.execute(select(CustUdharRow).order_by(CustUdharRow.name)).scalars()
        out: list[dict] = []
        for r in rows:
            doc = doctors.get(r.doctor_id) if r.doctor_id else None
            rep = repeat_map.get(r.customer_id, {})
            out.append(CustomerListView(
                customerId=r.customer_id, name=r.name, phone=r.phone, address=r.address,
                isPatient=r.is_patient, optIn=r.opt_in, balance=r.balance,
                accountType=r.account_type or "individual",
                creditMode=r.credit_mode or "open",
                softWarningAmount=int(r.soft_warning_amount or 0),
                allowWhenOwnerAway=bool(r.allow_when_owner_away),
                ownerGuidance=r.owner_guidance or "",
                householdCount=hh_counts.get(r.customer_id, 0),
                doctorId=r.doctor_id,
                doctorName=(r.doctor_name or (doc["name"] if doc else None)),
                doctorAddress=(doc["address"] if doc else None),
                purchaseCount=int(rep.get("purchaseCount") or 0),
                lastPurchaseDate=str(rep.get("lastPurchaseDate") or ""),
                expectedReviewDate=str(rep.get("expectedReviewDate") or ""),
                daysUntilReview=rep.get("daysUntilReview"),
                repeatDueSoon=bool(rep.get("repeatDueSoon")),
                openRequestCount=len(rep.get("openRequests") or []),
            ).model_dump())
        return out


class CustomerRepeatPreviewsQuery:
    """`customer.getRepeatPreviews {customerId?, withinDays?, onlyDue?}` — reviewable
    repeat-customer order previews with previous order details, expected review dates,
    current stock, incoming quantities, and unresolved requests. Never auto-orders."""
    name = "customer.getRepeatPreviews"

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def read(self, params: dict, session: Session) -> list[dict]:
        within = int(params.get("withinDays") or 7)
        data = _build_repeat_data(self._qb, session, within_days=within)
        cid = params.get("customerId")
        if cid:
            return [data[cid]] if cid in data else []
        rows = [v for v in data.values() if v["purchaseCount"] > 0 or v["openRequests"]]
        if params.get("onlyDue"):
            rows = [v for v in rows if v["repeatDueSoon"] or v["openRequests"]]
        rows.sort(key=lambda r: (
            0 if r["repeatDueSoon"] else 1,
            r["daysUntilReview"] if r["daysUntilReview"] is not None else 9999,
            r["customerName"],
        ))
        return rows


class HouseholdProjector:
    name = "cust_household_members"
    context = "customer"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("HouseholdMemberUpserted", "HouseholdMemberRemoved")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "HouseholdMemberRemoved":
            row = session.get(CustHouseholdMemberRow, p["memberId"])
            if row is not None:
                session.delete(row)
            return
        mid = p["memberId"]
        row = session.get(CustHouseholdMemberRow, mid)
        if row is None:
            row = CustHouseholdMemberRow(member_id=mid, primary_customer_id=p["primaryCustomerId"], name=p["name"])
            session.add(row)
        row.primary_customer_id = p["primaryCustomerId"]
        row.name = p["name"]
        row.relation = p.get("relation", "family")
        row.phone = p.get("phone")
        row.can_buy_on_credit = bool(p.get("canBuyOnCredit", True))
        row.can_collect = bool(p.get("canCollect", True))
        row.is_beneficiary = bool(p.get("isBeneficiary", True))

    def reset(self, session: Session) -> None:
        session.execute(delete(CustHouseholdMemberRow))


class CreditReviewProjector:
    name = "cust_credit_reviews"
    context = "customer"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in (
            "CreditReviewFlagged", "CreditReviewResolved",
            "CreditApprovalRequested", "CreditApprovalDecided",
        )

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "CreditReviewFlagged":
            rid = p["reviewId"]
            if session.get(CustCreditReviewRow, rid) is None:
                session.add(CustCreditReviewRow(
                    review_id=rid, kind="review", customer_id=p["customerId"],
                    customer_name=p.get("customerName", ""), sale_id=p.get("saleId", ""),
                    bill_no=p.get("billNo", ""), amount=int(p.get("amount") or 0),
                    balance_before=int(p.get("balanceBefore") or 0),
                    balance_after=int(p.get("balanceAfter") or 0),
                    oldest_days=int(p.get("oldestDays") or 0),
                    buyer_name=p.get("buyerName", ""), staff_name=p.get("staffName", ""),
                    reason=p.get("reason", ""), status="pending", created_at=ev.wall,
                ))
        elif ev.type == "CreditReviewResolved":
            row = session.get(CustCreditReviewRow, p["reviewId"])
            if row is not None:
                row.status = "reviewed"
                row.owner_note = p.get("ownerNote", "")
                row.decided_at = ev.wall
        elif ev.type == "CreditApprovalRequested":
            aid = p["approvalId"]
            if session.get(CustCreditReviewRow, aid) is None:
                session.add(CustCreditReviewRow(
                    review_id=aid, kind="approval", customer_id=p["customerId"],
                    customer_name=p.get("customerName", ""), sale_id=p.get("saleId", ""),
                    amount=int(p.get("amount") or 0),
                    balance_before=int(p.get("balanceBefore") or 0),
                    balance_after=int(p.get("balanceBefore") or 0) + int(p.get("amount") or 0),
                    oldest_days=int(p.get("oldestDays") or 0),
                    buyer_name=p.get("buyerName", ""), staff_name=p.get("staffName", ""),
                    reason=p.get("note", "") or "Owner approval requested",
                    status="pending", created_at=ev.wall,
                ))
        elif ev.type == "CreditApprovalDecided":
            row = session.get(CustCreditReviewRow, p["approvalId"])
            if row is not None:
                row.status = p["decision"]
                row.owner_note = p.get("note", "")
                row.decided_at = ev.wall

    def reset(self, session: Session) -> None:
        session.execute(delete(CustCreditReviewRow))


def building_name(address: str | None) -> str:
    """Return only the building / first line of a stored address (no full street/city)."""
    raw = (address or "").strip()
    if not raw:
        return ""
    return raw.split(",")[0].strip()


class CustomerSearchHouseholdQuery:
    """`customer.searchWithHousehold {q}` — search both primary customer accounts
    and registered household members without creating duplicate accounts."""
    name = "customer.searchWithHousehold"

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def read(self, params: dict, session: Session) -> list[dict]:
        q = (params.get("q") or "").strip().lower()
        today = session.execute(select(EventRow.wall).order_by(EventRow.hlc.desc())).scalars().first()
        today_str = (today or date.today().isoformat())[:10]
        from .udhar import fold_ageing
        doctors = {
            d["doctorId"]: d.get("name") or ""
            for d in (self._qb.dispatch(Query(name="doctor.list", params={})).data or [])
        }
        customers = {c.customer_id: c for c in session.execute(select(CustUdharRow)).scalars()}
        members_by_cid: dict[str, list[dict]] = {}
        matched_member_cids: dict[str, list[CustHouseholdMemberRow]] = {}
        for m in session.execute(select(CustHouseholdMemberRow).order_by(CustHouseholdMemberRow.name)).scalars():
            members_by_cid.setdefault(m.primary_customer_id, []).append({
                "memberId": m.member_id, "name": m.name, "relation": m.relation, "phone": m.phone,
                "canBuyOnCredit": bool(m.can_buy_on_credit), "canCollect": bool(m.can_collect),
                "isBeneficiary": bool(m.is_beneficiary),
            })
            if q and (q in m.name.lower() or (m.phone and q in m.phone.lower())):
                matched_member_cids.setdefault(m.primary_customer_id, []).append(m)

        out: list[dict] = []
        for cid, c in customers.items():
            cname = (c.name or "").lower()
            cphone = (c.phone or "").lower()
            m_hits = matched_member_cids.get(cid, [])
            primary_matches = (not q) or (q in cname) or (q in cphone)
            if not primary_matches and not m_hits:
                continue
            oldest = 0
            if c.balance > 0:
                oldest = fold_ageing(EventStore.stream(session, "customer_udhar", cid), today_str).oldest_days
            base_hit = {
                "customerId": cid,
                "name": c.name or cid,
                "phone": c.phone,
                "address": c.address,
                "buildingName": building_name(c.address),
                "doctorId": c.doctor_id,
                "doctorName": c.doctor_name or doctors.get(c.doctor_id or "", "") or None,
                "balance": c.balance,
                "oldestDays": oldest,
                "accountType": c.account_type or "individual",
                "creditMode": c.credit_mode or "open",
                "softWarningAmount": int(c.soft_warning_amount or 0),
                "allowWhenOwnerAway": bool(c.allow_when_owner_away),
                "ownerGuidance": c.owner_guidance or "",
                "householdMembers": members_by_cid.get(cid, []),
            }
            if primary_matches:
                out.append({**base_hit, "matchedMember": None})
            for m in m_hits:
                out.append({
                    **base_hit,
                    "matchedMember": {
                        "memberId": m.member_id, "name": m.name,
                        "relation": m.relation, "canBuyOnCredit": bool(m.can_buy_on_credit),
                    },
                })
        out.sort(key=lambda x: (1 if x["matchedMember"] else 0, (x["name"] or "").lower()))
        return out[:25]


class CustomerPurchaseRecallQuery:
    """`customer.searchPurchaseHistory {customerId?, q?}` — searchable customer &
    household medicine purchase memory supporting customer name, bill number,
    brand, salt, manufacturer, doctor, date, and visual/usage clues. Candidates
    always require pharmacist verification before dispense."""
    name = "customer.searchPurchaseHistory"

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def read(self, params: dict, session: Session) -> list[dict]:
        cid = str(params.get("customerId") or "").strip()
        q = str(params.get("q") or "").strip().lower()
        member_filter = party_key(str(params.get("memberName") or "").strip())
        products = {
            p["productId"]: p
            for p in (self._qb.dispatch(Query(name="inventory.listProducts", params={})).data or [])
        }
        batch_to_prod: dict[str, str] = {}
        for ev in session.execute(select(EventRow).where(EventRow.type == "BatchLotReceived").order_by(EventRow.seq)).scalars():
            p = json.loads(ev.payload)
            if p.get("batchId"):
                batch_to_prod[p["batchId"]] = p.get("productId", "")
        cust = session.get(CustUdharRow, cid) if cid else None
        cust_key = party_key(cust.name or "") if cust and cust.name else ""
        hh_rows = (
            list(session.execute(select(CustHouseholdMemberRow).where(CustHouseholdMemberRow.primary_customer_id == cid)).scalars())
            if cid else []
        )
        hh_keys = {party_key(m.name) for m in hh_rows if m.name}
        hh_relation_by_key = {party_key(m.name): (m.relation or "Family") for m in hh_rows if m.name}

        returned_by_sale_line: dict[tuple[str, str], int] = {}
        for ev in session.execute(select(EventRow).where(EventRow.type == "CustomerReturnRecorded")).scalars():
            rp = json.loads(ev.payload)
            key = (str(rp.get("saleId") or ""), str(rp.get("lineId") or ""))
            returned_by_sale_line[key] = returned_by_sale_line.get(key, 0) + int(rp.get("qty") or 0)

        hits: list[dict] = []
        tokens = [tok for tok in q.split() if tok]
        for ev in session.execute(select(EventRow).where(EventRow.type == "SaleSettled").order_by(EventRow.seq.desc())).scalars():
            p = json.loads(ev.payload)
            scid = p.get("customerId") or ""
            doc = p.get("document") or {}
            doc_cust_name = str(doc.get("customerName") or p.get("buyerName") or "")
            dkey = party_key(doc.get("customerName") or "")
            bkey = party_key(p.get("buyerName") or "")
            pkey = party_key(p.get("patientName") or "")
            if cid:
                matches_cid = (
                    scid == cid
                    or (cust_key and (dkey == cust_key or bkey == cust_key or pkey == cust_key))
                    or (dkey in hh_keys or bkey in hh_keys or pkey in hh_keys)
                )
                if not matches_cid:
                    continue
            sale_id = str(p.get("saleId") or "")
            bill_no = str(p.get("billNo") or sale_id)
            sale_date = ev.wall[:10]
            prescriber = str(doc.get("prescriber") or doc.get("doctor") or p.get("prescriber") or "")
            buyer = str(p.get("buyerName") or doc.get("customerName") or "")
            patient = str(p.get("patientName") or "")
            patient_relation = (
                hh_relation_by_key.get(pkey)
                or hh_relation_by_key.get(bkey)
                or ("Self" if (cust_key and (pkey == cust_key or bkey == cust_key)) else "")
            )
            if member_filter:
                matches_member = (
                    (pkey and pkey == member_filter)
                    or (bkey and bkey == member_filter)
                    or (member_filter == cust_key and not (pkey in hh_keys) and not (bkey in hh_keys))
                )
                if not matches_member:
                    continue
            doc_lines = {dl.get("lineId"): dl for dl in (doc.get("lines") or []) if dl.get("lineId")}
            for ln in p.get("lines", []):
                lid = str(ln.get("lineId") or "")
                dl = doc_lines.get(lid, {})
                pid = str(ln.get("medId") or dl.get("productId") or batch_to_prod.get(ln.get("batchId") or "", "") or "")
                pr = products.get(pid, {})
                brand = str(pr.get("brand") or ln.get("medName") or dl.get("name") or pid)
                molecule = str(pr.get("molecule") or "")
                strength = str(pr.get("strength") or "")
                form = str(pr.get("form") or "")
                mfr = str(pr.get("mfr") or dl.get("manufacturer") or "")
                clues = str(pr.get("informalClues") or "")
                hay = " ".join([
                    brand, molecule, strength, form, mfr, clues, prescriber,
                    buyer, patient, patient_relation, doc_cust_name, bill_no, sale_date,
                ]).lower()
                if tokens and not all(tok in hay for tok in tokens):
                    continue
                pack = max(int(pr.get("packSize") or dl.get("packSize") or 1), 1)
                qty = int(ln.get("qty") or dl.get("baseQty") or 0)
                ret_qty = returned_by_sale_line.get((sale_id, lid), 0)
                hits.append({
                    "saleId": sale_id,
                    "billNo": bill_no,
                    "lineId": lid,
                    "date": sale_date,
                    "customerId": scid or None,
                    "customerName": doc_cust_name or "Walk-in",
                    "medId": pid,
                    "brand": brand,
                    "molecule": molecule,
                    "strength": strength,
                    "form": form,
                    "category": str(pr.get("category") or "General"),
                    "mrp": int(ln.get("price") or dl.get("mrp") or 0),
                    "mfr": mfr,
                    "informalClues": clues,
                    "packSize": pack,
                    "qty": qty,
                    "soldUnit": str(ln.get("saleUnit") or dl.get("unit") or "tab"),
                    "alreadyReturnedBaseQty": ret_qty,
                    "remainingBaseQty": max(0, qty - ret_qty),
                    "netLineTotal": int(dl.get("amount") or 0),
                    "strips": -(-qty // pack) if pack > 1 else qty,
                    "prescriber": prescriber,
                    "buyerName": buyer,
                    "patientName": patient,
                    "patientRelation": patient_relation,
                    "inStock": int(pr.get("onHand") or 0) > 0,
                })
                if len(hits) >= 40:
                    return hits
        return hits

