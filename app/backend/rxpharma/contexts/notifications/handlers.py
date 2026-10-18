"""Standing-awareness feed (M1 scaffold; M7 completion). Notifications is the
pharmacist's "don't forget" surface. It composes what already exists — bills
waiting to print, parked sales, ageing receivables, deliveries in flight —
entirely through the query bus, so it owns no foreign tables (Repository Design
§4). Notes are consequence-ranked (critical > warning > info) before returning.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ...contracts.envelopes import Query

_RANK = {"critical": 0, "warning": 1, "info": 2}


class NotificationsQuery:
    name = "notifications.list"

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def read(self, params: dict, session: Session) -> list[dict]:
        notes: list[dict] = []

        # the event log failed its checksum check: every write is stopped
        integrity = self._qb.dispatch(Query(name="system.getIntegrity", params={})).data
        if not integrity.get("ok", True):
            notes.append({
                "id": "integrity-failed", "kind": "system", "severity": "critical",
                "title": "Records stopped: the shop's record failed its safety check",
                "detail": "Nothing can be saved until it is restored from the last good backup.",
            })

        # the counter is slower than its budget
        latency = self._qb.dispatch(Query(name="system.getLatency", params={})).data
        if latency.get("counterSlow"):
            notes.append({
                "id": "counter-slow", "kind": "system", "severity": "warning",
                "title": f"Counter is slow: {latency['counterP95Ms']:.0f} ms (target {latency['budgetMs']:.0f} ms)",
                "detail": "Close other programs on this PC, or check what else it is doing.",
            })

        jobs = self._qb.dispatch(Query(name="printing.getJobs", params={"limit": 200})).data
        failed = [j for j in jobs if j["status"] == "failed"]
        queued = [j for j in jobs if j["status"] == "queued"]
        if failed:
            notes.append({
                "id": "print-failed", "kind": "print", "severity": "warning",
                "title": f"{len(failed)} bill(s) failed to print",
                "detail": "Printer offline — hand-write now and reprint later.",
            })
        if queued:
            notes.append({
                "id": "print-queued", "kind": "print", "severity": "info",
                "title": f"{len(queued)} bill(s) waiting to print",
                "detail": "Queued — the counter was never blocked.",
            })

        parked = self._qb.dispatch(Query(name="sale.getParked", params={})).data
        if parked:
            notes.append({
                "id": "parked", "kind": "sale", "severity": "info",
                "title": f"{len(parked)} parked sale(s)",
                "detail": "Resume from the Counter when the customer returns.",
            })

        # two counters sold the last strip at once: the sales stand, the shelf is counted
        flags = self._qb.dispatch(Query(name="inventory.getCountFlags", params={})).data
        if flags:
            first = flags[0]
            more = f" and {len(flags) - 1} more" if len(flags) > 1 else ""
            notes.append({
                "id": "count-shelf", "kind": "stock", "severity": "warning",
                "title": f"Count this shelf: {first['brand']} batch {first['batchNo']}{more}",
                "detail": "More was sold than the record held - count the strips and adjust stock.",
            })

        # ageing receivables — private nudge, never public dunning (Ch17)
        receivables = self._qb.dispatch(Query(name="customer.getReceivables", params={})).data
        overdue = [r for r in receivables if r["bucket60plus"] > 0]
        if overdue:
            oldest = max(r["oldestDays"] for r in overdue)
            notes.append({
                "id": "udhar-overdue", "kind": "udhar", "severity": "warning",
                "title": f"{len(overdue)} udhar account(s) ageing 60+ days",
                "detail": f"Oldest is {oldest} days. Remind privately from Udhar — never in public.",
            })

        # deliveries in flight — dispatched but not yet handed over
        deliveries = self._qb.dispatch(Query(name="delivery.getAll", params={"active": True})).data
        pending = [d for d in deliveries if d["status"] == "dispatched"]
        if pending:
            notes.append({
                "id": "delivery-pending", "kind": "delivery", "severity": "info",
                "title": f"{len(pending)} delivery(ies) out for handover",
                "detail": "Record the proxy handover when confirmed.",
            })

        notes.sort(key=lambda n: _RANK.get(n["severity"], 3))
        return notes
