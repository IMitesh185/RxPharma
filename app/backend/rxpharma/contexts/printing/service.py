"""Print drain worker — attempts queued jobs through the ``DocumentPrinter`` port,
OFF the command path so a slow or down device never blocks the counter (DP-14).
A down device leaves the job queued for the next sweep; after a few attempts it
is marked ``failed`` (surfaced as a notification), but the sale is already
durably settled — printing can never lose or delay a bill.
"""
from __future__ import annotations

from sqlalchemy import select

from ...kernel.clock import Clock
from ...kernel.db import Database
from ...kernel.ports import DocumentPrinter
from .projectors import STATUS_FAILED, STATUS_PRINTED, STATUS_QUEUED, PrintJobRow

_MAX_ATTEMPTS = 5


class PrintService:
    """Owns the printer port + a private clock (its own, so the drain thread never
    shares mutable clock state with the command path)."""

    def __init__(self, db: Database, printer: DocumentPrinter, clock: Clock | None = None) -> None:
        self._db = db
        self._printer = printer
        self._clock = clock or Clock(node_id="printer")

    def drain_once(self, limit: int = 20) -> int:
        """Attempt up to ``limit`` queued jobs in one short write tx. Returns how
        many became ``printed`` this sweep."""
        printed = 0
        with self._db.begin() as s:
            jobs = list(s.execute(
                select(PrintJobRow)
                .where(PrintJobRow.status == STATUS_QUEUED)
                .order_by(PrintJobRow.created_hlc)
                .limit(limit)
            ).scalars())
            for job in jobs:
                ok = self._printer.enqueue(f"bill:{job.sale_id}", "thermal-80mm")
                job.attempts += 1
                job.updated_hlc = self._clock.hlc()
                if ok:
                    job.status = STATUS_PRINTED
                    printed += 1
                elif job.attempts >= _MAX_ATTEMPTS:
                    job.status = STATUS_FAILED
        return printed
