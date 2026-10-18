"""Expiry & Returns (E12, Module 02 §5, INV-13) — the value-recovery and disposal
paths. A short-dated lot inside its **return window** can be prepared, dispatched
back to its distributor, and credited; an **expired** lot is disposed lawfully and
can never return to saleable (INV-4/CON-9). The distributor return credit flows
into the payable ledger (mirroring a credit note)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m6 import (
    AcceptReturnInput,
    DisposeInput,
    PrepareReturnInput,
    ReturnRefInput,
    ReturnView,
)
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_RETURN = "return"
_BATCHLOT = "batchlot"
_RETURN_WINDOW_DAYS = 90


class ReturnRow(Base):
    __tablename__ = "inv_returns"

    return_id: Mapped[str] = mapped_column(String, primary_key=True)
    batch_id: Mapped[str] = mapped_column(String, index=True)
    distributor: Mapped[str] = mapped_column(String, default="")
    qty: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String, default="prepared")  # prepared|dispatched|accepted
    credit: Mapped[int] = mapped_column(Integer, default=0)


@dataclass
class ReturnState:
    exists: bool = False
    status: str = "prepared"
    batch_id: str = ""
    distributor: str = ""
    qty: int = 0


def fold_return(events: list[EventRow]) -> ReturnState:
    st = ReturnState()
    for ev in events:
        p = json.loads(ev.payload)
        if ev.type == "ReturnPrepared":
            st.exists = True
            st.status = "prepared"
            st.batch_id = p["batchId"]
            st.distributor = p.get("distributor", "")
            st.qty = p.get("qty", 0)
        elif ev.type == "ReturnDispatched":
            st.status = "dispatched"
        elif ev.type == "ReturnAccepted":
            st.status = "accepted"
    return st


class PrepareReturnHandler:
    name = "inventory.prepareReturn"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = PrepareReturnInput(**payload)
        batch = ctx.query("inventory.getBatch", {"id": data.batchId})
        if batch is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "batch", "no such batch")
        if batch["status"] not in ("saleable", "short_dated"):
            raise DomainRejection(ErrorCode.NOT_RETURNABLE, "INV-13", f"a {batch['status']} lot is not returnable")
        today = ctx.clock.wall_iso()[:10]
        window_end = (date.fromisoformat(today) + timedelta(days=_RETURN_WINDOW_DAYS)).isoformat()
        if batch["exp"] < today:
            raise DomainRejection(ErrorCode.NOT_RETURNABLE, "INV-4", "an expired lot is disposed, not returned")
        if batch["exp"] > window_end:
            raise DomainRejection(ErrorCode.NOT_RETURNABLE, "INV-13",
                                  "lot is not yet in its return window (keep selling)")
        prov = ctx.query("search.provenance", {"batch": data.batchId}) or {}
        distributor = (prov.get("origin") or {}).get("distributor", "") if prov else ""
        return_id = ctx.idgen.uuid7()
        ev = NewEvent(_RETURN, return_id, "ReturnPrepared", {
            "returnId": return_id, "batchId": data.batchId, "distributor": distributor, "qty": batch["qty"],
        })
        return HandlerResult(events=[ev], result={"returnId": return_id, "distributor": distributor})


class DispatchReturnHandler:
    name = "inventory.dispatchReturn"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ReturnRefInput(**payload)
        st = fold_return(ctx.load(_RETURN, data.returnId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "return", "no such return")
        if st.status != "prepared":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "return.status", f"return is {st.status}")
        return HandlerResult(events=[
            NewEvent(_RETURN, data.returnId, "ReturnDispatched", {"returnId": data.returnId, "batchId": st.batch_id, "qty": st.qty}),
            NewEvent(_BATCHLOT, st.batch_id, "BatchReturned", {"batchId": st.batch_id, "returnId": data.returnId}),
        ], result={"ok": True})


class AcceptReturnHandler:
    name = "return.accept"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = AcceptReturnInput(**payload)
        st = fold_return(ctx.load(_RETURN, data.returnId))
        if not st.exists:
            raise DomainRejection(ErrorCode.NOT_FOUND, "return", "no such return")
        if st.status != "dispatched":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "return.status", f"return is {st.status}")
        ev = NewEvent(_RETURN, data.returnId, "ReturnAccepted", {
            "returnId": data.returnId, "distributor": st.distributor, "credit": data.credit,
        })
        return HandlerResult(events=[ev], result={"credit": data.credit, "distributor": st.distributor})


class DisposeHandler:
    name = "inventory.dispose"
    context = "inventory"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = DisposeInput(**payload)
        batch = ctx.query("inventory.getBatch", {"id": data.batchId})
        if batch is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "batch", "no such batch")
        if batch["status"] not in ("expired", "recalled", "segregated"):
            raise DomainRejection(ErrorCode.NOT_DISPOSABLE, "CON-9",
                                  "only expired/recalled/segregated stock is disposed")
        ev = NewEvent(_BATCHLOT, data.batchId, "BatchDisposed", {"batchId": data.batchId, "reason": data.reason})
        return HandlerResult(events=[ev], result={"ok": True})


class ReturnProjector:
    name = "inv_returns"
    context = "inventory"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("ReturnPrepared", "ReturnDispatched", "ReturnAccepted")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "ReturnPrepared":
            if session.get(ReturnRow, p["returnId"]) is None:
                session.add(ReturnRow(
                    return_id=p["returnId"], batch_id=p["batchId"], distributor=p.get("distributor", ""),
                    qty=p.get("qty", 0), status="prepared",
                ))
        elif ev.type == "ReturnDispatched":
            row = session.get(ReturnRow, p["returnId"])
            if row is not None:
                row.status = "dispatched"
        elif ev.type == "ReturnAccepted":
            row = session.get(ReturnRow, p["returnId"])
            if row is not None:
                row.status = "accepted"
                row.credit = p.get("credit", 0)

    def reset(self, session: Session) -> None:
        session.execute(delete(ReturnRow))


class GetReturnsQuery:
    name = "inventory.getReturns"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(ReturnRow)
        if params.get("status"):
            stmt = stmt.where(ReturnRow.status == params["status"])
        rows = session.execute(stmt.order_by(ReturnRow.return_id.desc())).scalars()
        return [
            ReturnView(returnId=r.return_id, batchId=r.batch_id, distributor=r.distributor,
                       qty=r.qty, status=r.status, credit=r.credit).model_dump()
            for r in rows
        ]
