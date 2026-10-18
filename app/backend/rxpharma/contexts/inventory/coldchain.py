"""Cold-chain (Module 02 §5 cold state). The cold store keeps a defensible
temperature history; an out-of-range reading raises an **excursion** that renders
the chain non-intact until dispositioned (O-2 gates W1 opening). A silent sensor
is honest "no record", never a fabricated OK (W1). Manual `confirmIntact` is the
attestation fallback when there is no sensor.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import Boolean, Float, Integer, String, delete
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m3 import ColdReadingRef, ColdStateView, DispositionInput, RecordReadingInput
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_COLDSTORE = "coldstore"
_MAIN = "main"
_LOW_C = 2.0
_HIGH_C = 8.0


class ColdStateRow(Base):
    __tablename__ = "inv_cold_state"

    id: Mapped[str] = mapped_column(String, primary_key=True)   # "main"
    state: Mapped[str] = mapped_column(String, default="intact")   # intact | excursion
    open_excursion_id: Mapped[str | None] = mapped_column(String, nullable=True)
    has_record: Mapped[bool] = mapped_column(Boolean, default=False)
    last_temp: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_taken: Mapped[str | None] = mapped_column(String, nullable=True)
    last_in_range: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_disposition: Mapped[str | None] = mapped_column(String, nullable=True)


class ColdReadingRow(Base):
    __tablename__ = "inv_cold_readings"   # append-only (Module 02 §9)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    taken_at: Mapped[str] = mapped_column(String, index=True)
    temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    in_range: Mapped[bool] = mapped_column(Boolean, default=True)


@dataclass
class ColdState:
    exists: bool = False
    state: str = "intact"
    open_excursion_id: str | None = None


def fold_coldstore(events: list[EventRow]) -> ColdState:
    st = ColdState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "ExcursionDetected":
            st.exists = True
            st.state = "excursion"
            st.open_excursion_id = p["excursionId"]
        elif ev.type in ("ColdChainReadingTaken", "ColdChainConfirmedIntact"):
            st.exists = True  # a reading/attestation never clears an excursion by itself
        elif ev.type == "ColdChainDispositioned":
            st.state = "intact"
            st.open_excursion_id = None
    return st


class RecordReadingHandler:
    name = "coldchain.recordReading"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecordReadingInput(**payload)
        st = fold_coldstore(ctx.load(_COLDSTORE, _MAIN))
        in_range = _LOW_C <= data.tempC <= _HIGH_C
        taken = ctx.clock.wall_iso()
        if not in_range and st.state != "excursion":
            exc = ctx.idgen.uuid7()
            ev = NewEvent(_COLDSTORE, _MAIN, "ExcursionDetected", {
                "excursionId": exc, "tempC": data.tempC, "takenAt": taken,
            })
            return HandlerResult(events=[ev], result={"excursionId": exc, "inRange": False})
        ev = NewEvent(_COLDSTORE, _MAIN, "ColdChainReadingTaken", {
            "tempC": data.tempC, "takenAt": taken, "inRange": in_range,
        })
        return HandlerResult(events=[ev], result={"inRange": in_range})


class ConfirmIntactHandler:
    name = "coldchain.confirmIntact"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        taken = ctx.clock.wall_iso()
        ev = NewEvent(_COLDSTORE, _MAIN, "ColdChainConfirmedIntact", {"takenAt": taken})
        return HandlerResult(events=[ev], result={"ok": True})


class DispositionHandler:
    name = "coldchain.disposition"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = DispositionInput(**payload)
        if data.disposition not in ("held", "disposed"):
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "disposition", "disposition must be held|disposed")
        st = fold_coldstore(ctx.load(_COLDSTORE, _MAIN))
        if st.state != "excursion" or not st.open_excursion_id:
            raise DomainRejection(ErrorCode.NO_EXCURSION, "coldchain", "no open excursion to disposition")
        ev = NewEvent(_COLDSTORE, _MAIN, "ColdChainDispositioned", {
            "excursionId": st.open_excursion_id, "disposition": data.disposition, "note": data.note,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class ColdChainProjector:
    name = "inv_cold_state"
    context = "inventory"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in (
            "ColdChainReadingTaken", "ExcursionDetected",
            "ColdChainConfirmedIntact", "ColdChainDispositioned",
        )

    def _state(self, session: Session) -> ColdStateRow:
        row = session.get(ColdStateRow, _MAIN)
        if row is None:
            row = ColdStateRow(id=_MAIN, state="intact")
            session.add(row)
        return row

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        row = self._state(session)
        if ev.type == "ColdChainReadingTaken":
            session.add(ColdReadingRow(taken_at=p["takenAt"], temp_c=p.get("tempC"), in_range=p["inRange"]))
            row.has_record = True
            row.last_temp = p.get("tempC")
            row.last_taken = p["takenAt"]
            row.last_in_range = p["inRange"]
        elif ev.type == "ExcursionDetected":
            session.add(ColdReadingRow(taken_at=p["takenAt"], temp_c=p.get("tempC"), in_range=False))
            row.state = "excursion"
            row.open_excursion_id = p["excursionId"]
            row.has_record = True
            row.last_temp = p.get("tempC")
            row.last_taken = p["takenAt"]
            row.last_in_range = False
        elif ev.type == "ColdChainConfirmedIntact":
            session.add(ColdReadingRow(taken_at=p["takenAt"], temp_c=None, in_range=True))
            row.has_record = True
            row.last_taken = p["takenAt"]
            row.last_in_range = True
        elif ev.type == "ColdChainDispositioned":
            row.state = "intact"
            row.open_excursion_id = None
            row.last_disposition = p["disposition"]

    def reset(self, session: Session) -> None:
        session.execute(delete(ColdReadingRow))
        session.execute(delete(ColdStateRow))


class GetColdStateQuery:
    name = "inventory.getColdState"

    def read(self, params: dict, session: Session) -> dict:
        row = session.get(ColdStateRow, _MAIN)
        if row is None:
            return ColdStateView(state="intact", hasRecord=False).model_dump()
        last = None
        if row.last_taken is not None:
            last = ColdReadingRef(tempC=row.last_temp, takenAt=row.last_taken, inRange=bool(row.last_in_range))
        return ColdStateView(
            state=row.state, hasRecord=row.has_record, lastReading=last,
            openExcursionId=row.open_excursion_id, lastDisposition=row.last_disposition,
        ).model_dump()
