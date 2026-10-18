"""Doctor master (prescriber directory). A thin, first-class context so a
scheduled sale can name a real prescriber and a customer can be linked to the
doctor they visit. Event-sourced like every other context: `doctor.upsert`
emits `DoctorUpserted`, folded into the `doc_doctors` read model.
"""
from __future__ import annotations

import json

from sqlalchemy import String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.doctors import DoctorUpsertInput, DoctorView
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_DOCTOR = "doctor"


class DoctorRow(Base):
    __tablename__ = "doc_doctors"

    doctor_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    phone: Mapped[str | None] = mapped_column(String, nullable=True)
    address: Mapped[str | None] = mapped_column(String, nullable=True)
    speciality: Mapped[str] = mapped_column(String, default="")
    reg_no: Mapped[str] = mapped_column(String, default="")


class DoctorUpsertHandler:
    name = "doctor.upsert"
    context = "doctors"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = DoctorUpsertInput(**payload)
        did = data.doctorId or f"doc-{ctx.idgen.uuid7()[:12]}"
        ev = NewEvent(_DOCTOR, did, "DoctorUpserted", {
            "doctorId": did, "name": data.name, "phone": data.phone,
            "address": data.address, "speciality": data.speciality, "regNo": data.regNo,
        })
        return HandlerResult(events=[ev], result={"doctorId": did})


class DoctorProjector:
    name = "doc_doctors"
    context = "doctors"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "DoctorUpserted"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        row = session.get(DoctorRow, p["doctorId"])
        if row is None:
            session.add(DoctorRow(
                doctor_id=p["doctorId"], name=p["name"], phone=p.get("phone"),
                address=p.get("address"), speciality=p.get("speciality", ""), reg_no=p.get("regNo", ""),
            ))
        else:
            row.name = p["name"]
            row.phone = p.get("phone")
            row.address = p.get("address")
            row.speciality = p.get("speciality", "")
            row.reg_no = p.get("regNo", "")

    def reset(self, session: Session) -> None:
        session.execute(delete(DoctorRow))


def _view(row: DoctorRow) -> dict:
    return DoctorView(
        doctorId=row.doctor_id, name=row.name, phone=row.phone,
        address=row.address, speciality=row.speciality, regNo=row.reg_no,
    ).model_dump()


class DoctorListQuery:
    name = "doctor.list"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(select(DoctorRow).order_by(DoctorRow.name)).scalars()
        return [_view(r) for r in rows]


class DoctorGetQuery:
    name = "doctor.get"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(DoctorRow, params["id"])
        return _view(row) if row is not None else None


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    command_bus.register(DoctorUpsertHandler())
    query_bus.register(DoctorListQuery())
    query_bus.register(DoctorGetQuery())
    projections.register(DoctorProjector())
