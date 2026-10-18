"""Customer & Udhar (M1: settle target only, per Build Plan). The udhar balance
moves when Billing emits `UdharExtended` in the four-knots settle. Full module
(reminders, ageing, dignity) lands in M7.
"""
from __future__ import annotations

import json

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.envelopes import Query
from ...contracts.m1 import CustomerView
from ...contracts.m7 import CustomerListView
from ...kernel.db import Base
from ...kernel.event_store import EventRow


class CustUdharRow(Base):
    __tablename__ = "cust_udhar"

    customer_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str | None] = mapped_column(String, nullable=True)
    phone: Mapped[str | None] = mapped_column(String, nullable=True)  # null = verified no-phone (O-16)
    address: Mapped[str | None] = mapped_column(String, nullable=True)
    is_patient: Mapped[bool] = mapped_column(default=False)
    doctor_id: Mapped[str | None] = mapped_column(String, nullable=True)  # doctor they usually visit
    opt_in: Mapped[bool] = mapped_column(default=False)               # WhatsApp reminder consent
    balance: Mapped[int] = mapped_column(Integer, default=0)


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
                    doctor_id=p.get("doctorId"),
                    opt_in=bool(p.get("remindOptIn", False)), balance=0,
                ))
            else:
                row.name = p.get("name")
                row.phone = p.get("phone")
                row.address = p.get("address")
                row.is_patient = bool(p.get("isPatient", False))
                row.doctor_id = p.get("doctorId")
                row.opt_in = bool(p.get("remindOptIn", False))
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


class CustomerListQuery:
    """`customer.list` — the Customers directory: every customer with contact,
    outstanding udhar, and the doctor they visit (resolved from the Doctor master
    via the query bus, never a foreign table)."""
    name = "customer.list"

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def read(self, params: dict, session: Session) -> list[dict]:
        doctors = {
            d["doctorId"]: d
            for d in self._qb.dispatch(Query(name="doctor.list", params={})).data
        }
        rows = session.execute(select(CustUdharRow).order_by(CustUdharRow.name)).scalars()
        out: list[dict] = []
        for r in rows:
            doc = doctors.get(r.doctor_id) if r.doctor_id else None
            out.append(CustomerListView(
                customerId=r.customer_id, name=r.name, phone=r.phone, address=r.address,
                isPatient=r.is_patient, optIn=r.opt_in, balance=r.balance,
                doctorId=r.doctor_id,
                doctorName=(doc["name"] if doc else None),
                doctorAddress=(doc["address"] if doc else None),
            ).model_dump())
        return out
