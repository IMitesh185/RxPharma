from __future__ import annotations

import json

from sqlalchemy import Integer, String, Text, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from ...contracts.errors import DomainRejection, ErrorCode
from ...contracts.printing import PrintOutcome, RequestBillPrint
from ...kernel.buses import HandlerResult
from ...kernel.db import Base
from ...kernel.event_store import NewEvent
from .renderer import render_bill
from .settings import read_settings


class OutputRequestRow(Base):
    __tablename__ = "prn_output_requests"
    job_id: Mapped[str] = mapped_column(String, primary_key=True)
    sale_id: Mapped[str] = mapped_column(String, index=True)
    bill_no: Mapped[str] = mapped_column(String, index=True)
    at: Mapped[str] = mapped_column(String)
    mode: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    message: Mapped[str] = mapped_column(String, default="")
    request_json: Mapped[str] = mapped_column(Text)


def choose_layout(settings, mode=None):
    preferences = settings["printing"]
    chosen = mode or preferences["defaultMode"]
    if chosen not in ("preprinted", "plain"):
        raise DomainRejection(ErrorCode.VALIDATION_FAILED, "paper", "Select a valid paper mode.")
    if not preferences["configured"]:
        raise DomainRejection(ErrorCode.VALIDATION_FAILED, "printing", "Configure Bill Printing in Settings first. The bill remains saved.")
    if chosen == "plain" and not preferences["plainPaperEnabled"]:
        raise DomainRejection(ErrorCode.VALIDATION_FAILED, "plain paper", "Plain Paper is not enabled in Settings.")
    return chosen, preferences[chosen]


class RequestPrintHandler:
    name = "printing.request"
    context = "printing"

    def handle(self, payload, context):
        try:
            data = RequestBillPrint.model_validate(payload)
        except ValueError as error:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "print", "Choose a saved bill and paper mode.") from error
        document = context.query("printing.getBill", {"saleId": data.saleId})
        if not document:
            raise DomainRejection(ErrorCode.NOT_FOUND, "bill", "Save the bill before printing.")
        current = read_settings(context.session)
        mode, layout = choose_layout(current, data.mode)
        layout = {**layout, "background": ""}
        try:
            rendered = render_bill(document, layout, mode)
        except ValueError as error:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "layout", str(error)) from error
        if mode == "plain" and not document.get("pharmacy", {}).get("name"):
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "pharmacy", "This older bill has no saved pharmacy header. Use its pre-printed paper.")
        job_id = context.idgen.uuid7()
        request = {"jobId": job_id, "saleId": data.saleId, "billNo": document["billNo"],
                   "at": context.clock.wall_iso(), "mode": mode, "settingsVersion": current["version"],
                   "layout": layout, "document": document, "pages": rendered["pages"]}
        return HandlerResult(events=[NewEvent("bill_print", job_id, "BillPrintRequested", request)],
                             result={"jobId": job_id, "billNo": document["billNo"], "mode": mode, "pages": rendered["pages"]})


class ReportPrintHandler:
    name = "printing.report"
    context = "printing"

    def handle(self, payload, context):
        data = PrintOutcome.model_validate(payload)
        row = context.session.get(OutputRequestRow, data.jobId)
        if row is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "print", "Print request not found.")
        if row.status in ("submitted", "cancelled", "failed"):
            return HandlerResult(events=[], result={"status": row.status})
        return HandlerResult(events=[NewEvent("bill_print", data.jobId, "BillPrintReported", data.model_dump())],
                             result={"status": data.status})


class OutputRequestProjector:
    name = "prn_output_requests"
    context = "printing"
    version = 1

    def handles(self, event_type):
        return event_type in ("BillPrintRequested", "BillPrintReported")

    def apply(self, session, event):
        payload = json.loads(event.payload)
        row = session.get(OutputRequestRow, payload["jobId"])
        if event.type == "BillPrintRequested" and row is None:
            session.add(OutputRequestRow(job_id=payload["jobId"], sale_id=payload["saleId"], bill_no=payload["billNo"],
                at=payload["at"], mode=payload["mode"], status="ready", message="", request_json=json.dumps(payload, ensure_ascii=False)))
        elif event.type == "BillPrintReported" and row:
            row.status = payload["status"]
            row.message = payload.get("message", "")

    def reset(self, session):
        session.execute(delete(OutputRequestRow))


class GetOutputQuery:
    name = "printing.getOutput"

    def read(self, params, session):
        row = session.get(OutputRequestRow, params.get("jobId", ""))
        if not row:
            return None
        request = json.loads(row.request_json)
        return {**render_bill(request["document"], request["layout"], request["mode"]),
                "jobId": row.job_id, "status": row.status, "billNo": row.bill_no, "mode": row.mode}


class ListOutputsQuery:
    name = "printing.getHistory"

    def read(self, params, session):
        rows = session.scalars(select(OutputRequestRow).where(OutputRequestRow.sale_id == params.get("saleId", ""))
            .order_by(OutputRequestRow.at.desc()).limit(100)).all()
        return [{"jobId": row.job_id, "billNo": row.bill_no, "at": row.at, "mode": row.mode,
                 "status": row.status, "message": row.message} for row in rows]