"""Messaging context (M7 / ADR-019: the WhatsApp courier).

The courier is **opt-in, one-to-one, offline-queued, and never a public dunning**.
Like the print outbox, a projector reacts POST-COMMIT to a domain event and
enqueues a message; a drain worker (started in the composition root) attempts the
``MessagingCourier`` port off the command path. If the API is down the job simply
waits — messages queue offline and send on reconnect; nothing is lost, nothing
blocks a workflow. A no-phone customer never reaches here (the reminder is routed
to "in person" upstream, O-16).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from sqlalchemy import Integer, String, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.m7 import MessageView
from ...kernel.clock import Clock
from ...kernel.db import Base, Database
from ...kernel.event_store import EventRow
from ...kernel.ports import MessagingCourier

STATUS_QUEUED = "queued"
STATUS_SENT = "sent"


class MsgJobRow(Base):
    __tablename__ = "msg_outbox"

    job_id: Mapped[str] = mapped_column(String, primary_key=True)   # = source event_id
    to_phone: Mapped[str] = mapped_column(String, index=True)
    kind: Mapped[str] = mapped_column(String)                       # udhar | delivery
    body: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default=STATUS_QUEUED, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_hlc: Mapped[str] = mapped_column(String)
    updated_hlc: Mapped[str | None] = mapped_column(String, nullable=True)


class MessagingOutboxProjector:
    """Enqueue a WhatsApp job when a reminder is *queued* or a delivery dispatched
    for a customer who has a phone. Idempotent by source event_id."""
    name = "msg_outbox"
    context = "messaging"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in (
            "UdharReminded", "DeliveryDispatched", "CustomerOrderArrived",
            "RecallCustomerNotified", "CreditApprovalRequested",
        )

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        phone = p.get("phone")
        if ev.type in ("UdharReminded", "CustomerOrderArrived", "RecallCustomerNotified", "CreditApprovalRequested") and p.get("outcome") != "queued":
            return  # in_person / not_opted_in / in_app -> nothing to send (O-16)
        if not phone:
            return
        if session.get(MsgJobRow, ev.event_id) is not None:
            return
        session.add(MsgJobRow(
            job_id=ev.event_id, to_phone=phone, kind=p.get("kind", ev.type),
            body=p.get("body", ""), status=STATUS_QUEUED, attempts=0, created_hlc=ev.hlc,
        ))

    def reset(self, session: Session) -> None:
        session.execute(delete(MsgJobRow))


class GetMessagesQuery:
    name = "messaging.getJobs"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(MsgJobRow)
        if params.get("status"):
            stmt = stmt.where(MsgJobRow.status == params["status"])
        rows = session.execute(stmt.order_by(MsgJobRow.created_hlc.desc()).limit(params.get("limit", 200))).scalars()
        return [
            MessageView(jobId=r.job_id, to=r.to_phone, kind=r.kind, body=r.body, status=r.status).model_dump()
            for r in rows
        ]


class MessagingService:
    """Drains the outbox through the ``MessagingCourier`` port off the command path.
    A down courier leaves the job queued (no drop, no block) — the offline queue."""

    def __init__(self, db: Database, courier: MessagingCourier, clock: Clock | None = None) -> None:
        self._db = db
        self._courier = courier
        self._clock = clock or Clock(node_id="courier")

    def drain_once(self, limit: int = 20) -> int:
        sent = 0
        with self._db.begin() as s:
            jobs = list(s.execute(
                select(MsgJobRow).where(MsgJobRow.status == STATUS_QUEUED)
                .order_by(MsgJobRow.created_hlc).limit(limit)
            ).scalars())
            for job in jobs:
                ok = self._courier.send(job.to_phone, job.body)
                job.attempts += 1
                job.updated_hlc = self._clock.hlc()
                if ok:
                    job.status = STATUS_SENT
                    sent += 1
                # not ok -> stays queued for the next sweep (send on reconnect)
        return sent


class FileCourier:
    """Stand-in WhatsApp Cloud API adapter — writes each message as a small
    artifact under ``out_dir`` and reports success (ADR-019; real adapter later)."""

    def __init__(self, out_dir: str) -> None:
        self._dir = out_dir
        os.makedirs(out_dir, exist_ok=True)

    def send(self, to: str | None, message: str) -> bool:
        if not to:
            return False  # no-phone never sends (defence in depth)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        path = os.path.join(self._dir, f"wa_{to}_{stamp}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"to: {to}\nsent_at: {datetime.now(timezone.utc).isoformat()}\n\n{message}\n")
        return True


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    query_bus.register(GetMessagesQuery())
    projections.register(MessagingOutboxProjector())
