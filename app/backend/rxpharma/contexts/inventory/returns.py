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
        if int(batch.get("qty") or 0) <= 0:
            raise DomainRejection(ErrorCode.NOT_RETURNABLE, "INV-13", "this batch has no remaining stock to return")
        existing = ctx.session.execute(
            select(ReturnRow).where(ReturnRow.batch_id == data.batchId)
        ).scalars().first()
        if existing is not None:
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "return.duplicate",
                                  "a return has already been prepared for this batch")
        today = ctx.clock.wall_iso()[:10]
        window_end = (date.fromisoformat(today) + timedelta(days=_RETURN_WINDOW_DAYS)).isoformat()
        if batch["exp"] < today:
            raise DomainRejection(ErrorCode.NOT_RETURNABLE, "INV-4", "an expired lot is disposed, not returned")
        if batch["exp"] > window_end:
            raise DomainRejection(ErrorCode.NOT_RETURNABLE, "INV-13",
                                  "lot is not yet in its return window (keep selling)")
        prov = ctx.query("search.provenance", {"batch": data.batchId}) or {}
        distributor = (prov.get("origin") or {}).get("distributor", "") if prov else ""
        if not distributor and batch.get("sourceInvoiceId"):
            from ..receiving.projectors import InvoiceRow
            inv = ctx.session.get(InvoiceRow, batch["sourceInvoiceId"])
            if inv is not None:
                distributor = inv.distributor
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
        from ..payments import PayCreditNoteRow
        from ..procurement import ProcDistributorRow
        from ..receiving.projectors import InvoiceRow
        from .handlers import _parse_recovery_bps, _purchase_cost
        from .projectors import BatchLotRow, ProductRow

        stmt = select(ReturnRow)
        if params.get("status"):
            stmt = stmt.where(ReturnRow.status == params["status"])
        rows = list(session.execute(stmt.order_by(ReturnRow.return_id.desc())).scalars())
        if not rows:
            return []
        batches = {
            b.batch_id: b
            for b in session.execute(select(BatchLotRow).where(BatchLotRow.batch_id.in_({r.batch_id for r in rows}))).scalars()
        }
        products = {
            p.product_id: p
            for p in session.execute(select(ProductRow)).scalars()
        }
        inv_ids = {b.source_invoice_id for b in batches.values() if b.source_invoice_id}
        invoices = {
            inv.invoice_id: inv
            for inv in session.execute(select(InvoiceRow).where(InvoiceRow.invoice_id.in_(inv_ids))).scalars()
        } if inv_ids else {}
        dist_terms = {
            d.name: (d.terms or "")
            for d in session.execute(select(ProcDistributorRow)).scalars()
        }
        cns = {
            c.cn_id: c.status
            for c in session.execute(select(PayCreditNoteRow).where(PayCreditNoteRow.cn_id.in_({r.return_id for r in rows}))).scalars()
        }
        out: list[dict] = []
        for r in rows:
            b = batches.get(r.batch_id)
            prod = products.get(b.product_id) if b else None
            pack = max(int(prod.pack_size if prod else 1), 1)
            inv = invoices.get(b.source_invoice_id) if (b and b.source_invoice_id) else None
            dist = r.distributor or (inv.distributor if inv else "")
            cost_info = _purchase_cost(session, b) if b else {}
            rate = int(cost_info.get("purchaseRate") or 0)
            acq_val = round(r.qty * rate / pack) if rate > 0 and r.qty > 0 else 0
            policy = dist_terms.get(dist, "")
            rec_bps = _parse_recovery_bps(policy)
            est_rec = round(acq_val * rec_bps / 10000) if (rec_bps is not None and acq_val > 0) else None
            out.append(
                ReturnView(
                    returnId=r.return_id,
                    batchId=r.batch_id,
                    productId=b.product_id if b else "",
                    brand=prod.brand if prod else (b.product_id if b else ""),
                    batchNo=b.batch_no if b else "",
                    exp=b.exp if b else "",
                    packSize=pack,
                    sourceInvoiceId=(b.source_invoice_id or "") if b else "",
                    invoiceNo=inv.invoice_no if inv else "",
                    invoiceDate=inv.date if inv else "",
                    purchaseRate=rate,
                    acquisitionValue=acq_val,
                    returnPolicy=policy,
                    recoveryBps=rec_bps,
                    estimatedRecovery=est_rec,
                    distributor=dist,
                    qty=r.qty,
                    status=r.status,
                    credit=r.credit,
                    creditNoteStatus=cns.get(r.return_id, ""),
                ).model_dump()
            )
        return out

