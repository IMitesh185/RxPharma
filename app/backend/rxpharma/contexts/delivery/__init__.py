"""Delivery context (M7 / E22 Delivery, W8, Ch18: the blind hand-off).

A home delivery is scheduled, dispatched, handed over, and settled. The person
who actually receives it — often a neighbour or child (the **proxy**) — is
recorded **distinct from the patient**, so the chain of custody stays honest.
Settlement can go to udhar (a knot to the customer's running balance), cash, or
upi. Dispatch optionally nudges the customer over WhatsApp (opt-in only).
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m7 import (
    DeliveryRefInput,
    DeliveryScheduleInput,
    DeliverySettleInput,
    DeliveryView,
    ProxyHandoverInput,
)
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_DELIVERY = "delivery"
_UDHAR = "customer_udhar"


class DeliveryRow(Base):
    __tablename__ = "dlv_deliveries"

    delivery_id: Mapped[str] = mapped_column(String, primary_key=True)
    customer_id: Mapped[str] = mapped_column(String, index=True)
    patient_id: Mapped[str | None] = mapped_column(String, nullable=True)
    by_time: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="scheduled")  # scheduled|dispatched|delivered|settled
    receiver: Mapped[str | None] = mapped_column(String, nullable=True)  # proxy, distinct from patient
    total: Mapped[int] = mapped_column(Integer, default=0)
    method: Mapped[str | None] = mapped_column(String, nullable=True)


@dataclass
class DeliveryState:
    exists: bool = False
    status: str = "scheduled"
    customer_id: str = ""
    patient_id: str | None = None
    total: int = 0


def fold_delivery(events: list[EventRow]) -> DeliveryState:
    st = DeliveryState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "DeliveryScheduled":
            st.exists = True
            st.status = "scheduled"
            st.customer_id = p["customerId"]
            st.patient_id = p.get("patientId")
            st.total = p.get("total", 0)
        elif ev.type == "DeliveryDispatched":
            st.status = "dispatched"
        elif ev.type == "ProxyHandoverRecorded":
            st.status = "delivered"
        elif ev.type == "DeliverySettled":
            st.status = "settled"
    return st


class ScheduleDeliveryHandler:
    name = "delivery.schedule"
    context = "delivery"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = DeliveryScheduleInput(**payload)
        total = sum(it.price * it.qty for it in data.items)
        did = ctx.idgen.uuid7()
        ev = NewEvent(_DELIVERY, did, "DeliveryScheduled", {
            "deliveryId": did, "customerId": data.customerId, "patientId": data.patientId,
            "items": [it.model_dump() for it in data.items], "byTime": data.byTime, "total": total,
        })
        return HandlerResult(events=[ev], result={"deliveryId": did, "total": total})


class DispatchDeliveryHandler:
    name = "delivery.dispatch"
    context = "delivery"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = DeliveryRefInput(**payload)
        st = fold_delivery(ctx.load(_DELIVERY, data.deliveryId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "delivery", "no such delivery")
        if st.status != "scheduled":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "delivery.status", f"delivery is {st.status}")
        # opt-in WhatsApp nudge (skipped honestly if no phone / not opted in)
        cust = ctx.query("customer.get", {"id": st.customer_id}) or {}
        phone = cust.get("phone") if cust.get("optIn") else None
        body = ""
        if phone:
            body = (f"Namaste{(' ' + cust['name']) if cust.get('name') else ''}, your RxPharma order is "
                    f"on its way. Please keep Rs {st.total / 100:.2f} ready. Dhanyavaad.")
        ev = NewEvent(_DELIVERY, data.deliveryId, "DeliveryDispatched", {
            "deliveryId": data.deliveryId, "customerId": st.customer_id,
            "phone": phone, "body": body, "kind": "delivery",
        })
        return HandlerResult(events=[ev], result={"nudged": bool(phone)})


class ProxyHandoverHandler:
    name = "delivery.recordProxyHandover"
    context = "delivery"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ProxyHandoverInput(**payload)
        st = fold_delivery(ctx.load(_DELIVERY, data.deliveryId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "delivery", "no such delivery")
        if st.status not in ("dispatched", "scheduled"):
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "delivery.status", f"delivery is {st.status}")
        ev = NewEvent(_DELIVERY, data.deliveryId, "ProxyHandoverRecorded", {
            "deliveryId": data.deliveryId, "receiver": data.receiver, "patientId": st.patient_id,
        })
        return HandlerResult(events=[ev], result={"receiver": data.receiver})


class SettleDeliveryHandler:
    name = "delivery.settle"
    context = "delivery"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = DeliverySettleInput(**payload)
        st = fold_delivery(ctx.load(_DELIVERY, data.deliveryId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "delivery", "no such delivery")
        if st.status == "settled":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "delivery.status", "already settled")
        if st.total <= 0:
            raise DomainRejection(ErrorCode.NOTHING_TO_SETTLE, "delivery.settle", "nothing to settle")
        events = [NewEvent(_DELIVERY, data.deliveryId, "DeliverySettled", {
            "deliveryId": data.deliveryId, "method": data.method, "total": st.total, "customerId": st.customer_id,
        })]
        result = {"total": st.total}
        if data.method == "udhar":  # knot to the customer's running balance
            from ...contexts.customer.udhar import current_balance
            balance = current_balance(ctx.load(_UDHAR, st.customer_id)) + st.total
            events.append(NewEvent(_UDHAR, st.customer_id, "UdharExtended", {
                "customerId": st.customer_id, "amount": st.total, "balance": balance,
            }))
            result["udharBalance"] = balance
        return HandlerResult(events=events, result=result)


class DeliveryProjector:
    name = "dlv_deliveries"
    context = "delivery"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("DeliveryScheduled", "DeliveryDispatched", "ProxyHandoverRecorded", "DeliverySettled")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        did = p["deliveryId"]
        row = session.get(DeliveryRow, did)
        if ev.type == "DeliveryScheduled":
            if row is None:
                session.add(DeliveryRow(
                    delivery_id=did, customer_id=p["customerId"], patient_id=p.get("patientId"),
                    by_time=p.get("byTime", ""), status="scheduled", total=p.get("total", 0),
                ))
        elif row is not None:
            if ev.type == "DeliveryDispatched":
                row.status = "dispatched"
            elif ev.type == "ProxyHandoverRecorded":
                row.status = "delivered"
                row.receiver = p.get("receiver")
            elif ev.type == "DeliverySettled":
                row.status = "settled"
                row.method = p.get("method")

    def reset(self, session: Session) -> None:
        session.execute(delete(DeliveryRow))


class GetDeliveriesQuery:
    name = "delivery.getAll"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(DeliveryRow)
        if params.get("active"):
            stmt = stmt.where(DeliveryRow.status.in_(("scheduled", "dispatched", "delivered")))
        rows = session.execute(stmt.order_by(DeliveryRow.delivery_id.desc())).scalars()
        return [
            DeliveryView(
                deliveryId=r.delivery_id, customerId=r.customer_id, patientId=r.patient_id,
                byTime=r.by_time, status=r.status, receiver=r.receiver, total=r.total, method=r.method,
            ).model_dump()
            for r in rows
        ]


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    for h in (ScheduleDeliveryHandler(), DispatchDeliveryHandler(), ProxyHandoverHandler(), SettleDeliveryHandler()):
        command_bus.register(h)
    query_bus.register(GetDeliveriesQuery())
    projections.register(DeliveryProjector())
