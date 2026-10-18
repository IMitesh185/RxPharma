"""Compliance (M1 slice) — materialises the Scheduled Sale Register from
Billing's `ScheduledRegisterEntryOpened/Closed` events (Database §7: the register
table is owned by Compliance's projector, never written by another context).
Full readiness/artifacts arrive in M4.
"""
from __future__ import annotations

import json

from sqlalchemy import Boolean, Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.m1 import RegisterEntryView
from ...kernel.db import Base
from ...kernel.event_store import EventRow


class RegisterRow(Base):
    __tablename__ = "cmp_scheduled_register"

    entry_id: Mapped[str] = mapped_column(String, primary_key=True)
    sale_id: Mapped[str] = mapped_column(String, index=True)
    patient: Mapped[str | None] = mapped_column(String, nullable=True)
    drug: Mapped[str] = mapped_column(String)
    qty: Mapped[int] = mapped_column(Integer)
    prescriber: Mapped[str | None] = mapped_column(String, nullable=True)
    date: Mapped[str] = mapped_column(String)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)


class RegisterProjector:
    name = "cmp_scheduled_register"
    context = "compliance"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("ScheduledRegisterEntryOpened", "ScheduledRegisterEntryClosed")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "ScheduledRegisterEntryOpened":
            if session.get(RegisterRow, p["entryId"]) is None:
                session.add(RegisterRow(
                    entry_id=p["entryId"], sale_id=p["saleId"], patient=p.get("patient"),
                    drug=p["drug"], qty=p["qty"], prescriber=p.get("prescriber"),
                    date=p["date"], closed=False,
                ))
        elif ev.type == "ScheduledRegisterEntryClosed":
            row = session.get(RegisterRow, p["entryId"])
            if row is not None:
                row.closed = True

    def reset(self, session: Session) -> None:
        session.execute(delete(RegisterRow))


class GetRegisterQuery:
    name = "compliance.getRegister"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(select(RegisterRow).order_by(RegisterRow.date)).scalars()
        return [
            RegisterEntryView(
                entryId=r.entry_id, saleId=r.sale_id, patient=r.patient, drug=r.drug,
                qty=r.qty, prescriber=r.prescriber, date=r.date, closed=r.closed,
            ).model_dump()
            for r in rows
        ]
