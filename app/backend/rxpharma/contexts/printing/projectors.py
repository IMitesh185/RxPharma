"""Printing outbox (DP-14: the counter never blocks on the printer). A projector
reacts to Billing's ``SaleSettled`` POST-COMMIT (via the in-process event bus)
and enqueues a print job; the drain worker (service.py) attempts the device
through the ``DocumentPrinter`` port off the command path. If the printer is
down the job simply waits for the next sweep — nothing is lost, the pharmacist
hand-writes and reprints later.

The outbox is operational read-model state (like any projection), never the
event log; it is rebuildable from ``SaleSettled`` (a rebuild re-queues, which is
safe because printing is idempotent at the device boundary for our purposes).
"""
from __future__ import annotations

import json

from sqlalchemy import Integer, String, delete
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.db import Base
from ...kernel.event_store import EventRow

STATUS_QUEUED = "queued"
STATUS_PRINTED = "printed"
STATUS_FAILED = "failed"


class PrintJobRow(Base):
    __tablename__ = "prn_print_jobs"

    job_id: Mapped[str] = mapped_column(String, primary_key=True)   # = SaleSettled event_id
    sale_id: Mapped[str] = mapped_column(String, index=True)
    method: Mapped[str] = mapped_column(String)
    total: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String, default=STATUS_QUEUED, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_hlc: Mapped[str] = mapped_column(String)
    updated_hlc: Mapped[str | None] = mapped_column(String, nullable=True)


class PrintOutboxProjector:
    name = "prn_print_jobs"
    context = "printing"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "SaleSettled"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if p.get("deferPrint"):
            return
        if session.get(PrintJobRow, ev.event_id) is None:  # idempotent enqueue
            session.add(PrintJobRow(
                job_id=ev.event_id, sale_id=p["saleId"], method=p["method"],
                total=p["total"], status=STATUS_QUEUED, attempts=0, created_hlc=ev.hlc,
            ))

    def reset(self, session: Session) -> None:
        session.execute(delete(PrintJobRow))
