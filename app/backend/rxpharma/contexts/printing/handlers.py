"""Printing read queries — expose the outbox so the UI and the notifications feed
can see exactly what is waiting to print. Nothing is hidden (DP-14)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .projectors import PrintJobRow


class GetPrintJobsQuery:
    name = "printing.getJobs"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(PrintJobRow).order_by(PrintJobRow.created_hlc.desc())
        status = params.get("status")
        if status:
            stmt = stmt.where(PrintJobRow.status == status)
        rows = list(session.execute(stmt.limit(int(params.get("limit", 50)))).scalars())
        return [
            {
                "jobId": r.job_id, "saleId": r.sale_id, "method": r.method,
                "total": r.total, "status": r.status, "attempts": r.attempts,
            }
            for r in rows
        ]
