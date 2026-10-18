"""Mailbox context (Receiving import, Stage 1) — connect a distributor mailbox
and collect the bill files fetched from it into a "bills to bring in" queue.

Fetching runs OFF the request path in ``service.MailFetchService`` (wired in the
composition root, like the print/expiry sweeps). Each new attachment is recorded
via ``mailbox.recordFetched`` -> ``BillFileFetched`` -> the ``mail_inbound`` read
model. Reading the file into structured lines is the NEXT slice, not this one.

Credential note: the app password is a device credential. It is sealed (DPAPI)
and stored operationally in ``mail_config`` by ``mailbox.configure``; it never
enters an event, a view, or a log. ``mail_config`` is therefore written directly
(not via a projector) — the one deliberate exception to "handlers only emit
events", justified because a secret must stay out of the (syncable) event log.
"""
from __future__ import annotations

import json

from sqlalchemy import Integer, LargeBinary, String, delete, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.mailbox import (
    BillLinesView,
    ConfigureMailboxInput,
    MailInboundView,
    MailStatusView,
    MarkBroughtInInput,
    ParsedLineView,
    RecordFetchedInput,
    RecordParsedInput,
)
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import EventRow, NewEvent
from ..printing.settings import read_settings
from . import columnmaps as columnmaps  # noqa: F401  (registers the mail_column_maps table)

_MAILBOX = "mailbox"
STATUS_FETCHED = "fetched"
STATUS_BROUGHT_IN = "brought_in"
STATUS_DISMISSED = "dismissed"
# A bill sent in several formats keeps only its best-read row; the rest are
# collapsed to this parse status and hidden (one row per bill).
PARSE_SUPERSEDED = "superseded"


class MailConfigRow(Base):
    """Operational credential store — a single row, NOT event-sourced. Holds the
    DPAPI-sealed app password; never synced, never logged."""
    __tablename__ = "mail_config"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="main")
    address: Mapped[str] = mapped_column(String, default="")
    secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    host: Mapped[str] = mapped_column(String, default="imap.gmail.com")
    port: Mapped[int] = mapped_column(Integer, default=993)
    encrypted: Mapped[bool] = mapped_column(default=True)
    last_fetch_at: Mapped[str] = mapped_column(String, default="")
    last_error: Mapped[str] = mapped_column(String, default="")


class MailInboundRow(Base):
    __tablename__ = "mail_inbound"

    fetch_id: Mapped[str] = mapped_column(String, primary_key=True)
    distributor: Mapped[str] = mapped_column(String, default="")
    sender: Mapped[str] = mapped_column(String, default="")
    subject: Mapped[str] = mapped_column(String, default="")
    filename: Mapped[str] = mapped_column(String, default="")
    fmt: Mapped[str] = mapped_column(String, default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    received_at: Mapped[str] = mapped_column(String, default="")
    storage_path: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default=STATUS_FETCHED, index=True)
    parse_status: Mapped[str] = mapped_column(String, default="pending")
    invoice_no: Mapped[str] = mapped_column(String, default="")
    bill_date: Mapped[str] = mapped_column(String, default="")   # as printed on the bill
    total_items: Mapped[int] = mapped_column(Integer, default=0)
    bill_value: Mapped[int] = mapped_column(Integer, default=0)
    line_count: Mapped[int] = mapped_column(Integer, default=0)
    # The bill's medicines as printed, JSON. Receiving verifies the physical strips
    # against these, so the lines themselves are kept, not merely counted.
    lines_json: Mapped[str] = mapped_column(String, default="")
    created_hlc: Mapped[str] = mapped_column(String, default="")


# The distributor shown is whatever the BILL names (parsed from its content) — not
# the mailbox it arrived from. Matching the sender's registered email against a
# placed order is a later CROSS-CHECK, deliberately not the display value.


class ConfigureMailboxHandler:
    """Seal + store the mailbox credential (constructed in the composition root
    with the crypto adapter). Writes ``mail_config`` operationally and emits a
    secret-free ``MailboxConfigured`` breadcrumb for the audit log."""
    name = "mailbox.configure"
    context = "mailbox"

    def __init__(self, crypto) -> None:  # noqa: ANN001
        self._crypto = crypto

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        try:
            data = ConfigureMailboxInput(**(payload or {}))
        except Exception as exc:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "mailbox", str(exc)) from exc
        if "@" not in data.address:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "mailbox.address", "a valid email address is required")
        app_password = "".join(data.appPassword.split())   # app passwords are shown with cosmetic spaces
        if not app_password:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "mailbox.appPassword", "an app password is required")

        sealed = self._crypto.protect(app_password)
        cfg = ctx.session.get(MailConfigRow, "main")
        if cfg is None:
            cfg = MailConfigRow(id="main")
            ctx.session.add(cfg)
        cfg.address = data.address.strip()
        cfg.secret_enc = sealed
        cfg.host = data.host.strip() or "imap.gmail.com"
        cfg.port = data.port
        cfg.encrypted = bool(getattr(self._crypto, "available", True))
        cfg.last_error = ""

        ev = NewEvent(_MAILBOX, "main", "MailboxConfigured", {"address": cfg.address, "host": cfg.host})
        return HandlerResult(events=[ev], result={"ok": True, "encrypted": cfg.encrypted})


class RecordFetchedHandler:
    """Record one fetched attachment (dispatched by the fetch service, idempotent
    by correlation = the message uid). The raw file is already on disk; this only
    writes the metadata into the queue."""
    name = "mailbox.recordFetched"
    context = "mailbox"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecordFetchedInput(**(payload or {}))
        # Distributor is unknown until the bill is read — the parser fills it from the
        # hard copy. We do NOT guess it from the sender or the mailbox here.
        ev = NewEvent(_MAILBOX, data.uid, "BillFileFetched", {
            "uid": data.uid, "sender": data.sender, "subject": data.subject,
            "distributor": data.distributor, "filename": data.filename, "fmt": data.fmt,
            "size": data.size, "receivedAt": data.receivedAt, "storagePath": data.storagePath,
        })
        return HandlerResult(events=[ev], result={"fetchId": data.uid})


class MarkBroughtInHandler:
    """Move a fetched bill out of the queue — dismissed (not a bill) for now;
    the parser slice will use ``brought_in`` once a bill is read."""
    name = "mailbox.markBroughtIn"
    context = "mailbox"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = MarkBroughtInInput(**(payload or {}))
        ev = NewEvent(_MAILBOX, data.fetchId, "MailInboundUpdated", {
            "fetchId": data.fetchId, "status": data.outcome,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class RecordParsedHandler:
    """Record the structured read of a fetched bill (dispatched by the fetch
    service after it parses the file OFF the request path; idempotent by
    correlation = parse-<fetchId>). Pure — it only emits the event."""
    name = "mailbox.recordParsed"
    context = "mailbox"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        data = RecordParsedInput(**(payload or {}))
        ev = NewEvent(_MAILBOX, data.fetchId, "BillParsed", {
            "fetchId": data.fetchId, "status": data.status, "distributor": data.distributor,
            "invoiceNo": data.invoiceNo, "date": data.date, "totalItems": data.totalItems,
            "billValue": data.billValue, "lineCount": data.lineCount,
            "lines": [l.model_dump() for l in data.lines],
            "vendorGstin": data.vendorGstin, "buyerGstin": data.buyerGstin, "warnings": data.warnings,
        })
        return HandlerResult(events=[ev], result={"ok": True})


class MailInboundProjector:
    name = "mail_inbound"
    context = "mailbox"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("BillFileFetched", "MailInboundUpdated", "BillParsed")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "BillFileFetched":
            if session.get(MailInboundRow, p["uid"]) is not None:
                return  # idempotent re-fetch
            session.add(MailInboundRow(
                fetch_id=p["uid"], distributor=p.get("distributor", ""), sender=p.get("sender", ""),
                subject=p.get("subject", ""), filename=p.get("filename", ""), fmt=p.get("fmt", ""),
                size=p.get("size", 0), received_at=p.get("receivedAt", ""),
                storage_path=p.get("storagePath", ""), status=STATUS_FETCHED, created_hlc=ev.hlc,
            ))
        elif ev.type == "MailInboundUpdated":
            row = session.get(MailInboundRow, p["fetchId"])
            if row is not None:
                row.status = p.get("status", row.status)
        elif ev.type == "BillParsed":
            row = session.get(MailInboundRow, p["fetchId"])
            if row is not None:
                row.parse_status = p.get("status", "parsed")
                if p.get("distributor"):
                    row.distributor = p["distributor"]     # the hard copy names its own issuer
                row.invoice_no = p.get("invoiceNo", "")
                row.bill_date = p.get("date", "")
                row.total_items = int(p.get("totalItems", 0) or 0)
                row.bill_value = int(p.get("billValue", 0) or 0)
                row.line_count = int(p.get("lineCount", 0) or 0)
                if p.get("lines"):
                    # No schema change: the bill's header facts ride with its lines.
                    row.lines_json = json.dumps({
                        "lines": p["lines"], "vendorGstin": p.get("vendorGstin", ""),
                        "buyerGstin": p.get("buyerGstin", ""), "warnings": p.get("warnings", []),
                    })

    def reset(self, session: Session) -> None:
        session.execute(delete(MailInboundRow))


class GetMailStatusQuery:
    name = "mailbox.getStatus"

    def read(self, params: dict, session: Session) -> dict:
        waiting = session.execute(
            select(func.count()).select_from(MailInboundRow)
            .where(MailInboundRow.status == STATUS_FETCHED)
            .where(MailInboundRow.parse_status != PARSE_SUPERSEDED)
        ).scalar() or 0
        cfg = session.get(MailConfigRow, "main")
        if cfg is None:
            return MailStatusView(waiting=int(waiting)).model_dump()
        return MailStatusView(
            configured=bool(cfg.address and cfg.secret_enc),
            address=cfg.address, host=cfg.host,
            lastFetchAt=cfg.last_fetch_at or "", lastError=cfg.last_error or "",
            encrypted=bool(cfg.encrypted), waiting=int(waiting),
        ).model_dump()


class GetMailInboundQuery:
    name = "mailbox.getInbound"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(MailInboundRow).where(MailInboundRow.parse_status != PARSE_SUPERSEDED)
        status = params.get("status")
        if status:
            stmt = stmt.where(MailInboundRow.status == status)
        else:
            # The queue is what still NEEDS attention: a bill already taken into
            # receiving (or dismissed) is done with, and leaving it here would
            # invite importing the same goods twice.
            stmt = stmt.where(MailInboundRow.status == STATUS_FETCHED)
        rows = session.execute(
            stmt.order_by(MailInboundRow.created_hlc.desc()).limit(params.get("limit", 200))
        ).scalars().all()
        return [MailInboundView(
            fetchId=r.fetch_id, distributor=r.distributor, sender=r.sender, subject=r.subject,
            filename=r.filename, fmt=r.fmt, size=r.size, receivedAt=r.received_at, status=r.status,
            parseStatus=r.parse_status, invoiceNo=r.invoice_no, totalItems=r.total_items,
            billValue=r.bill_value, lineCount=r.line_count,
        ).model_dump() for r in rows]


class GetBillLinesQuery:
    """The medicines a bill lists. Receiving matches the physical strips against
    these, so an unparsed bill honestly returns no lines rather than an empty guess."""
    name = "mailbox.getBillLines"

    def read(self, params: dict, session: Session) -> dict:
        row = session.get(MailInboundRow, params.get("fetchId", ""))
        if row is None:
            return BillLinesView(fetchId=params.get("fetchId", "")).model_dump()
        stored = json.loads(row.lines_json) if row.lines_json else []
        if isinstance(stored, list):                      # bills read before header facts were kept
            stored = {"lines": stored}
        warnings = list(stored.get("warnings", []))
        shop = ((read_settings(session).get("pharmacy") or {}).get("gstin") or "").strip().upper()
        buyer = (stored.get("buyerGstin") or "").strip().upper()
        if shop and buyer and shop != buyer:
            warnings.insert(0, f"This bill is addressed to GSTIN {buyer}, not to this shop ({shop}). "
                               "Check it is yours before bringing it in.")
        return BillLinesView(
            fetchId=row.fetch_id, invoiceNo=row.invoice_no, distributor=row.distributor,
            parseStatus=row.parse_status, totalItems=row.total_items, billValue=row.bill_value,
            date=row.bill_date, broughtIn=row.status == STATUS_BROUGHT_IN,
            lines=[ParsedLineView(**l) for l in stored.get("lines", [])],
            vendorGstin=stored.get("vendorGstin", ""), buyerGstin=stored.get("buyerGstin", ""),
            warnings=warnings,
        ).model_dump()


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    # ConfigureMailboxHandler is registered in the composition root (needs the
    # crypto adapter), like the OCR query. Everything credential-free lives here.
    from .columnmaps import ColumnMapProjector, SaveColumnMapHandler
    command_bus.register(RecordFetchedHandler())
    command_bus.register(MarkBroughtInHandler())
    command_bus.register(RecordParsedHandler())
    command_bus.register(SaveColumnMapHandler())
    query_bus.register(GetMailStatusQuery())
    query_bus.register(GetMailInboundQuery())
    query_bus.register(GetBillLinesQuery())
    projections.register(MailInboundProjector())
    projections.register(ColumnMapProjector())
