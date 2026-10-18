"""Licence + Inspection + inspector Produce (Module 07). `produce(kind)` is the
inspector's "show me" button: it reconstructs a **read-only** artifact from
retained events/projections (never mutating the audited records, O-3) and logs
that the inspection artifact was produced. Licence status is computed against the
app clock (valid / near-expiry / lapsed)."""
from __future__ import annotations

import json
from datetime import date, timedelta

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m4 import InspectionView, LicenceCheckInput, LicenceView, ProduceInput, ProduceResult
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_LICENCE = "licence"
_INSPECTION = "inspection"
_NEAR_DAYS = 60

# kind -> the query whose data reconstructs the artifact (all read-only)
_PRODUCE = {
    "register": "compliance.getRegister",
    "retainedRx": "compliance.getRegister",   # the register is the retained scheduled-Rx record (INV-21)
    "coldChain": "inventory.getColdState",
    "licence": "compliance.getLicence",
    "recalls": "recall.getRecalls",
}


class LicenceRow(Base):
    __tablename__ = "cmp_licences"

    number: Mapped[str] = mapped_column(String, primary_key=True)
    holder: Mapped[str] = mapped_column(String, default="")
    valid_till: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="valid")


class InspectionRow(Base):
    __tablename__ = "cmp_inspections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[str] = mapped_column(String, index=True)
    kind: Mapped[str] = mapped_column(String)
    hlc: Mapped[str] = mapped_column(String)


def _licence_status(valid_till: str, today: str) -> str:
    if valid_till < today:
        return "lapsed"
    if valid_till <= (date.fromisoformat(today) + timedelta(days=_NEAR_DAYS)).isoformat():
        return "near_expiry"
    return "valid"


class LicenceCheckHandler:
    name = "licence.checkStatus"
    context = "compliance"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = LicenceCheckInput(**payload)
        today = ctx.clock.wall_iso()[:10]
        status = _licence_status(data.validTill, today)
        ev = NewEvent(_LICENCE, data.number, "LicenceStatusChecked", {
            "number": data.number, "holder": data.holder, "validTill": data.validTill, "status": status,
        })
        return HandlerResult(events=[ev], result={"status": status})


class ProduceHandler:
    name = "compliance.produce"
    context = "compliance"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ProduceInput(**payload)
        query_name = _PRODUCE.get(data.kind)
        if query_name is None:
            raise DomainRejection(ErrorCode.UNKNOWN_ARTIFACT, "produce.kind",
                                  f"'{data.kind}' is not a producible artifact")
        artifact = ctx.query(query_name, {})  # read-only reconstruction (O-3)
        today = ctx.clock.wall_iso()[:10]
        ev = NewEvent(_INSPECTION, ctx.idgen.uuid7(), "InspectionRecordProduced", {
            "kind": data.kind, "date": today,
        })
        result = ProduceResult(kind=data.kind, producedAt=today, artifact=artifact).model_dump()
        return HandlerResult(events=[ev], result=result)


class LicenceProjector:
    name = "cmp_licences"
    context = "compliance"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "LicenceStatusChecked"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        row = session.get(LicenceRow, p["number"])
        if row is None:
            session.add(LicenceRow(
                number=p["number"], holder=p.get("holder", ""), valid_till=p["validTill"], status=p["status"],
            ))
        else:
            row.holder = p.get("holder", row.holder)
            row.valid_till = p["validTill"]
            row.status = p["status"]

    def reset(self, session: Session) -> None:
        session.execute(delete(LicenceRow))


class InspectionProjector:
    name = "cmp_inspections"
    context = "compliance"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "InspectionRecordProduced"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        session.add(InspectionRow(date=p["date"], kind=p["kind"], hlc=ev.hlc))

    def reset(self, session: Session) -> None:
        session.execute(delete(InspectionRow))


class GetLicenceQuery:
    name = "compliance.getLicence"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.execute(select(LicenceRow)).scalars().first()
        if row is None:
            return None
        return LicenceView(number=row.number, holder=row.holder, validTill=row.valid_till, status=row.status).model_dump()


class GetInspectionsQuery:
    name = "compliance.getInspections"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(select(InspectionRow).order_by(InspectionRow.id.desc())).scalars()
        return [InspectionView(id=r.id, date=r.date, kind=r.kind).model_dump() for r in rows]
