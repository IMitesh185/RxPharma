"""Payments (E19/E11, Module 06) — the payable side of the ledger (the mirror of
Udhar). It folds each distributor's **true-net = gross - applied credit notes**
from events it consumes: `GoodsAccepted` (what the invoice bills) and
`CreditNoteExpected` (the shortage claim Receiving raised, O-5). A credit note
runs Expected -> Received -> Applied; applying it lowers the true-net. Recorded
payments reduce the due. Nothing is a separate ledger — it all re-folds."""
from __future__ import annotations

import json

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.m5 import (
    CreditNoteRefInput,
    CreditNoteView,
    DistributorView,
    ReconcileStatementInput,
    RecordInput,
    ReopenBillInput,
    ScheduleInput,
    SettleBillsInput,
)
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent

_PAYMENT = "payment"
_CREDITNOTE = "creditnote"
_BILL = "billpayment"


class PayDistributorRow(Base):
    __tablename__ = "pay_distributors"

    name: Mapped[str] = mapped_column(String, primary_key=True)
    gross: Mapped[int] = mapped_column(Integer, default=0)
    applied_cn: Mapped[int] = mapped_column(Integer, default=0)
    paid: Mapped[int] = mapped_column(Integer, default=0)


class PayCreditNoteRow(Base):
    __tablename__ = "pay_credit_notes"

    cn_id: Mapped[str] = mapped_column(String, primary_key=True)   # = discrepancyId
    distributor: Mapped[str] = mapped_column(String, index=True)
    amount: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String, default="expected")  # expected|received|applied


class PayPaymentRow(Base):
    __tablename__ = "pay_payments"

    payment_id: Mapped[str] = mapped_column(String, primary_key=True)
    distributor: Mapped[str] = mapped_column(String, index=True)
    amount: Mapped[int] = mapped_column(Integer, default=0)
    method: Mapped[str] = mapped_column(String, default="bank")
    status: Mapped[str] = mapped_column(String, default="scheduled")  # scheduled|recorded|reconciled
    due: Mapped[str] = mapped_column(String, default="")


class PayBillStatusRow(Base):
    """Per-bill settlement — the pharmacist marks a specific purchase bill Paid
    (any bill, any order), records how/when it was paid, and a bounced cheque can
    reopen it with a penalty. `penalty` accrues and is never cleared, so a paid
    bill that bounces owes its amount plus every charge since."""
    __tablename__ = "pay_bill_status"

    invoice_id: Mapped[str] = mapped_column(String, primary_key=True)
    distributor: Mapped[str] = mapped_column(String, index=True)
    paid: Mapped[bool] = mapped_column(default=False)
    method: Mapped[str] = mapped_column(String, default="")
    paid_at: Mapped[str] = mapped_column(String, default="")
    reference: Mapped[str] = mapped_column(String, default="")
    penalty: Mapped[int] = mapped_column(Integer, default=0)       # accrued bounce charges
    amount_paid: Mapped[int] = mapped_column(Integer, default=0)   # folded into distributor.paid; 0 when unpaid


def _distributor(session: Session, name: str) -> PayDistributorRow:
    row = session.get(PayDistributorRow, name)
    if row is None:
        row = PayDistributorRow(name=name, gross=0, applied_cn=0, paid=0)
        session.add(row)
    return row


class ScheduleHandler:
    name = "payments.schedule"
    context = "payments"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ScheduleInput(**payload)
        pid = ctx.idgen.uuid7()
        ev = NewEvent(_PAYMENT, pid, "PaymentScheduled", {
            "paymentId": pid, "distributor": data.distributor, "amount": data.amount,
            "method": data.method, "due": data.due,
        })
        return HandlerResult(events=[ev], result={"paymentId": pid})


class RecordHandler:
    name = "payments.record"
    context = "payments"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecordInput(**payload)
        pid = ctx.idgen.uuid7()
        ev = NewEvent(_PAYMENT, pid, "PaymentRecorded", {
            "paymentId": pid, "distributor": data.distributor, "amount": data.amount, "method": data.method,
        })
        return HandlerResult(events=[ev], result={"paymentId": pid})


class SettleBillsHandler:
    """Mark one or more purchase bills Paid (single, a clubbed selection, or every
    unpaid bill). The pharmacist chooses which bills — no forced oldest-first — and
    records how/when. Amount is the bill itself plus any accrued bounce penalty."""
    name = "payments.settleBills"
    context = "payments"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = SettleBillsInput(**payload)
        paid_at = data.paidAt or ctx.clock.wall_iso()[:10]
        events: list[NewEvent] = []
        settled: list[str] = []
        for invoice_id in data.invoiceIds:
            inv = ctx.query("receiving.getInvoice", {"id": invoice_id})
            if inv is None:
                raise DomainRejection(ErrorCode.NOT_FOUND, "bill", f"no such bill {invoice_id}")
            if inv["distributor"] != data.distributor:
                raise DomainRejection(ErrorCode.VALIDATION_FAILED, "bill", "bill belongs to another distributor")
            if inv["status"] != "accepted":
                raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "bill", "only a received bill can be paid")
            row = ctx.session.get(PayBillStatusRow, invoice_id)
            if row is not None and row.paid:
                continue                                   # already paid — skip inside a club
            base = sum(l["rate"] * l["orderedQty"] for l in inv["lines"])
            penalty = row.penalty if row is not None else 0
            events.append(NewEvent(_BILL, invoice_id, "BillPaid", {
                "invoiceId": invoice_id, "distributor": data.distributor, "amount": base + penalty,
                "method": data.method, "paidAt": paid_at, "reference": data.reference,
            }))
            settled.append(invoice_id)
        if not settled:
            raise DomainRejection(ErrorCode.NOTHING_TO_SETTLE, "bills", "these bills are already paid")
        return HandlerResult(events=events, result={"settled": settled, "count": len(settled)})


class ReopenBillHandler:
    """A settled bill's cheque bounced (or an agreement reopened it): move it back
    to Unpaid and add an optional penalty to what's owed on that bill."""
    name = "payments.reopenBill"
    context = "payments"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ReopenBillInput(**payload)
        row = ctx.session.get(PayBillStatusRow, data.invoiceId)
        if row is None or not row.paid:
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "bill", "only a paid bill can be reopened")
        ev = NewEvent(_BILL, data.invoiceId, "BillPaymentReversed", {
            "invoiceId": data.invoiceId, "distributor": row.distributor, "amount": row.amount_paid,
            "penalty": data.penalty, "reason": data.reason, "at": data.at or ctx.clock.wall_iso()[:10],
        })
        return HandlerResult(events=[ev], result={"ok": True})


class ReceiveCreditNoteHandler:
    name = "payments.receiveCreditNote"
    context = "payments"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = CreditNoteRefInput(**payload)
        cn = ctx.session.get(PayCreditNoteRow, data.cnId)
        if cn is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "creditNote", "no such credit note")
        if cn.status != "expected":
            raise DomainRejection(ErrorCode.ILLEGAL_TRANSITION, "cn.status", f"credit note is {cn.status}")
        ev = NewEvent(_CREDITNOTE, data.cnId, "CreditNoteReceived", {
            "cnId": data.cnId, "distributor": cn.distributor, "amount": cn.amount,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class ApplyCreditNoteHandler:
    name = "payments.applyCreditNote"
    context = "payments"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = CreditNoteRefInput(**payload)
        cn = ctx.session.get(PayCreditNoteRow, data.cnId)
        if cn is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "creditNote", "no such credit note")
        if cn.status != "received":
            raise DomainRejection(ErrorCode.CN_NOT_RECEIVED, "cn.status",
                                  "a credit note must be received before it is applied")
        ev = NewEvent(_CREDITNOTE, data.cnId, "CreditNoteApplied", {
            "cnId": data.cnId, "distributor": cn.distributor, "amount": cn.amount,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class ReconcileStatementHandler:
    name = "payments.reconcileStatement"
    context = "payments"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = ReconcileStatementInput(**payload)
        row = ctx.session.get(PayDistributorRow, data.distributor)
        local_due = (row.gross - row.applied_cn - row.paid) if row is not None else 0
        variance = data.statementAmount - local_due  # surfaced, not hidden (PB-4)
        ev = NewEvent(_PAYMENT, ctx.idgen.uuid7(), "DistributorStatementReconciled", {
            "distributor": data.distributor, "statementRef": data.statementRef,
            "localDue": local_due, "statementAmount": data.statementAmount, "variance": variance,
        })
        return HandlerResult(events=[ev], result={"localDue": local_due, "variance": variance})


class PaymentsProjector:
    name = "pay_ledger"
    context = "payments"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in (
            "GoodsAccepted", "CreditNoteExpected", "CreditNoteReceived", "CreditNoteApplied",
            "PaymentScheduled", "PaymentRecorded", "ReturnAccepted",
            "BillPaid", "BillPaymentReversed",
        )

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "GoodsAccepted":
            if p.get("distributor"):
                _distributor(session, p["distributor"]).gross += p.get("amount", 0)
        elif ev.type == "CreditNoteExpected":
            if session.get(PayCreditNoteRow, p["discrepancyId"]) is None:
                session.add(PayCreditNoteRow(
                    cn_id=p["discrepancyId"], distributor=p.get("distributor", ""),
                    amount=p["amount"], status="expected",
                ))
        elif ev.type == "ReturnAccepted":
            # a distributor return credit enters the ledger ready to apply
            if p.get("distributor") and session.get(PayCreditNoteRow, p["returnId"]) is None:
                session.add(PayCreditNoteRow(
                    cn_id=p["returnId"], distributor=p["distributor"], amount=p["credit"], status="received",
                ))
        elif ev.type == "CreditNoteReceived":
            cn = session.get(PayCreditNoteRow, p["cnId"])
            if cn is not None:
                cn.status = "received"
        elif ev.type == "CreditNoteApplied":
            cn = session.get(PayCreditNoteRow, p["cnId"])
            if cn is not None and cn.status != "applied":
                cn.status = "applied"
                _distributor(session, p["distributor"]).applied_cn += p["amount"]
        elif ev.type == "PaymentScheduled":
            if session.get(PayPaymentRow, p["paymentId"]) is None:
                session.add(PayPaymentRow(
                    payment_id=p["paymentId"], distributor=p["distributor"], amount=p["amount"],
                    method=p.get("method", "bank"), status="scheduled", due=p.get("due", ""),
                ))
        elif ev.type == "PaymentRecorded":
            if session.get(PayPaymentRow, p["paymentId"]) is None:
                session.add(PayPaymentRow(
                    payment_id=p["paymentId"], distributor=p["distributor"], amount=p["amount"],
                    method=p.get("method", "bank"), status="recorded",
                ))
            else:
                session.get(PayPaymentRow, p["paymentId"]).status = "recorded"
            _distributor(session, p["distributor"]).paid += p["amount"]
        elif ev.type == "BillPaid":
            row = session.get(PayBillStatusRow, p["invoiceId"])
            if row is None:
                row = PayBillStatusRow(invoice_id=p["invoiceId"], distributor=p["distributor"])
                session.add(row)
            if not row.paid:
                row.paid = True
                row.method = p.get("method", "")
                row.paid_at = p.get("paidAt", "")
                row.reference = p.get("reference", "")
                row.amount_paid = p["amount"]              # bill + any accrued penalty
                _distributor(session, p["distributor"]).paid += p["amount"]
        elif ev.type == "BillPaymentReversed":
            row = session.get(PayBillStatusRow, p["invoiceId"])
            if row is not None and row.paid:
                _distributor(session, p["distributor"]).paid -= row.amount_paid
                _distributor(session, p["distributor"]).gross += p.get("penalty", 0)
                row.paid = False
                row.amount_paid = 0
                row.method = ""
                row.paid_at = ""
                row.reference = ""
                row.penalty += p.get("penalty", 0)         # accrues; never cleared

    def reset(self, session: Session) -> None:
        session.execute(delete(PayBillStatusRow))
        session.execute(delete(PayPaymentRow))
        session.execute(delete(PayCreditNoteRow))
        session.execute(delete(PayDistributorRow))


def _pending(session: Session, name: str) -> int:
    return sum(
        c.amount for c in session.execute(
            select(PayCreditNoteRow).where(
                PayCreditNoteRow.distributor == name, PayCreditNoteRow.status.in_(("expected", "received"))
            )
        ).scalars()
    )


def _dist_view(session: Session, row: PayDistributorRow) -> DistributorView:
    true_net = row.gross - row.applied_cn
    return DistributorView(
        name=row.name, gross=row.gross, appliedCn=row.applied_cn, paid=row.paid,
        trueNet=true_net, due=true_net - row.paid, pendingCns=_pending(session, row.name),
    )


class GetTrueNetQuery:
    name = "payments.getTrueNet"

    def read(self, params: dict, session: Session) -> dict | None:
        row = session.get(PayDistributorRow, params["distributor"])
        return _dist_view(session, row).model_dump() if row is not None else None


class GetDueQuery:
    name = "payments.getDue"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(select(PayDistributorRow).order_by(PayDistributorRow.name)).scalars()
        return [_dist_view(session, r).model_dump() for r in rows]


class GetPendingCreditNotesQuery:
    name = "payments.getPendingCreditNotes"

    def read(self, params: dict, session: Session) -> list[dict]:
        statuses = ("expected", "received", "applied") if params.get("includeApplied") else ("expected", "received")
        stmt = select(PayCreditNoteRow).where(PayCreditNoteRow.status.in_(statuses))
        if params.get("distributor"):
            stmt = stmt.where(PayCreditNoteRow.distributor == params["distributor"])
        rows = session.execute(stmt.order_by(PayCreditNoteRow.cn_id)).scalars()
        return [
            CreditNoteView(cnId=c.cn_id, distributor=c.distributor, amount=c.amount, status=c.status).model_dump()
            for c in rows
        ]



class GetBillSettlementsQuery:
    """payments.getBillSettlements {distributor?} -> {invoiceId: {paid, method,
    paidAt, reference, penalty}} for the Distributor screen's per-bill ledger."""
    name = "payments.getBillSettlements"

    def read(self, params: dict, session: Session) -> dict:
        stmt = select(PayBillStatusRow)
        if params.get("distributor"):
            stmt = stmt.where(PayBillStatusRow.distributor == params["distributor"])
        return {
            r.invoice_id: {
                "invoiceId": r.invoice_id, "distributor": r.distributor, "paid": r.paid,
                "method": r.method, "paidAt": r.paid_at, "reference": r.reference, "penalty": r.penalty,
            }
            for r in session.execute(stmt).scalars()
        }


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    for h in (
        ScheduleHandler(), RecordHandler(), ReceiveCreditNoteHandler(),
        ApplyCreditNoteHandler(), ReconcileStatementHandler(),
        SettleBillsHandler(), ReopenBillHandler(),
    ):
        command_bus.register(h)
    for q in (GetTrueNetQuery(), GetDueQuery(), GetPendingCreditNotesQuery(), GetBillSettlementsQuery()):
        query_bus.register(q)
    projections.register(PaymentsProjector())
