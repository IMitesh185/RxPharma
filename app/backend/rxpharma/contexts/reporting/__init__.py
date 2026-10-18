"""Reporting context (M8 / W11, WF-04/WF-05: standing back).

Reports are **reconstructions of the retained event log**, not a separate ledger.
Every headline KPI is computed from the *same* events its drill-down detail sums,
so the two can never disagree (the O-18 fix). Query-only: this context owns no
tables and emits no events — it folds `sys_event_store` for sales figures and
composes the other contexts' read models through the query bus.
"""
from __future__ import annotations

import json

from sqlalchemy.orm import Session

from ...contracts.envelopes import Query
from ...kernel.event_store import EventRow, EventStore


def _today(session: Session) -> str:
    row = session.query(EventRow.wall).order_by(EventRow.hlc.desc()).first()
    from datetime import date
    return (row[0] if row else date.today().isoformat())[:10]


def _settled(session: Session):
    """Every SaleSettled fact, oldest first — the spine of the sales reports."""
    for ev in EventStore.all_ordered(session):
        if ev.type == "SaleSettled":
            yield ev, json.loads(ev.payload)


class _Composed:
    """Base for reports that compose other contexts' read models via the bus."""

    def __init__(self, query_bus) -> None:  # noqa: ANN001
        self._qb = query_bus

    def _q(self, name: str, params: dict | None = None):
        return self._qb.dispatch(Query(name=name, params=params or {})).data


# --------------------------------------------------------------------------- #
# Sales-based reports (folded straight from the event log)                       #
# --------------------------------------------------------------------------- #

class DayBookReport(_Composed):
    """report.dayBook — the day's takings, reconstructed from SaleSettled."""
    name = "report.dayBook"

    def read(self, params: dict, session: Session) -> dict:
        day = params.get("date") or _today(session)
        rows, by_method = [], {"paid": 0, "udhar": 0}
        for ev, p in _settled(session):
            if ev.wall[:10] != day:
                continue
            method = "udhar" if p["method"] == "udhar" else "paid"
            rows.append({"saleId": p["saleId"], "method": method, "total": p["total"],
                         "scheduled": p.get("scheduled", False), "customerId": p.get("customerId")})
            by_method[method] += p["total"]
        total = sum(r["total"] for r in rows)   # headline == Σ detail (O-18)
        return {"date": day, "total": total, "count": len(rows), "byMethod": by_method, "rows": rows}


class GstReport(_Composed):
    """report.gst — taxable turnover extract by day (tax computed at filing)."""
    name = "report.gst"

    def read(self, params: dict, session: Session) -> dict:
        frm, to = params.get("from"), params.get("to")
        by_day: dict[str, int] = {}
        total = count = 0
        for ev, p in _settled(session):
            d = ev.wall[:10]
            if (frm and d < frm) or (to and d > to):
                continue
            by_day[d] = by_day.get(d, 0) + p["total"]
            total += p["total"]
            count += 1
        rows = [{"date": d, "turnover": v} for d, v in sorted(by_day.items())]
        return {"turnover": total, "saleCount": count, "rows": rows}


class AdherenceReport(_Composed):
    """report.adherence — refill regularity, reconstructed per customer (Ch14)."""
    name = "report.adherence"

    def read(self, params: dict, session: Session) -> dict:
        agg: dict[str, dict] = {}
        for ev, p in _settled(session):
            cid = p.get("customerId")
            if not cid:
                continue
            a = agg.setdefault(cid, {"customerId": cid, "purchases": 0, "lastPurchase": ""})
            a["purchases"] += 1
            a["lastPurchase"] = max(a["lastPurchase"], ev.wall[:10])
        rows = sorted(agg.values(), key=lambda r: r["lastPurchase"], reverse=True)
        return {"patients": len(rows), "rows": rows}


class SalesByProductReport(_Composed):
    """report.salesByProduct {from?, to?} — units sold per PRODUCT in a date range,
    the velocity signal behind the Buying list. SaleSettled lines carry a batchId
    (not a productId), so each batch is mapped to its product from BatchLotReceived."""
    name = "report.salesByProduct"

    def read(self, params: dict, session: Session) -> dict:
        frm, to = params.get("from"), params.get("to")
        batch2product: dict[str, str] = {}
        for ev in EventStore.all_ordered(session):
            if ev.type == "BatchLotReceived":
                p = json.loads(ev.payload)
                if p.get("batchId"):
                    batch2product[p["batchId"]] = p.get("productId", "")
        by_product: dict[str, int] = {}
        for ev, p in _settled(session):
            d = ev.wall[:10]
            if (frm and d < frm) or (to and d > to):
                continue
            for ln in p.get("lines", []):
                pid = batch2product.get(ln.get("batchId"))
                if pid:
                    by_product[pid] = by_product.get(pid, 0) + int(ln.get("qty", 0))
        rows = [{"productId": k, "qty": v} for k, v in sorted(by_product.items(), key=lambda kv: -kv[1])]
        return {"from": frm, "to": to, "byProduct": by_product, "rows": rows}


# --------------------------------------------------------------------------- #
# Financial / operational / statutory reports (composed via the query bus)       #
# --------------------------------------------------------------------------- #

class ReceivablesReport(_Composed):
    """report.receivables — udhar exposure and ageing across every account."""
    name = "report.receivables"

    def read(self, params: dict, session: Session) -> dict:
        rows = self._q("customer.getReceivables")
        return {
            "total": sum(r["balance"] for r in rows),
            "bucket0_30": sum(r["bucket0_30"] for r in rows),
            "bucket31_60": sum(r["bucket31_60"] for r in rows),
            "bucket60plus": sum(r["bucket60plus"] for r in rows),
            "count": len(rows), "rows": rows,
        }


class PayablesReport(_Composed):
    """report.payables — what the shop owes its distributors (true-net, due)."""
    name = "report.payables"

    def read(self, params: dict, session: Session) -> dict:
        rows = self._q("payments.getDue")
        return {
            "totalDue": sum(r["due"] for r in rows),
            "totalTrueNet": sum(r["trueNet"] for r in rows),
            "totalGross": sum(r["gross"] for r in rows),
            "count": len(rows), "rows": rows,
        }


class ExpiryReport(_Composed):
    """report.expiry — units at risk (short-dated + expired), by status."""
    name = "report.expiry"

    def read(self, params: dict, session: Session) -> dict:
        rows = self._q("inventory.getExpiring")
        by_status: dict[str, int] = {}
        for r in rows:
            by_status[r["status"]] = by_status.get(r["status"], 0) + r["qty"]
        return {"unitsAtRisk": sum(r["qty"] for r in rows), "byStatus": by_status,
                "count": len(rows), "rows": rows}


class SchemeMarginReport(_Composed):
    """report.schemeMargin — the economics of live distributor schemes (CON-5)."""
    name = "report.schemeMargin"

    def read(self, params: dict, session: Session) -> dict:
        rows = self._q("scheme.getActive")
        accepted = [r for r in rows if r["status"] == "accepted"]
        return {"count": len(rows), "acceptedCount": len(accepted), "rows": rows}


class RegisterReport(_Composed):
    """report.register — the statutory scheduled-drugs register (INV-1/INV-2)."""
    name = "report.register"

    def read(self, params: dict, session: Session) -> dict:
        rows = self._q("compliance.getRegister")
        return {"count": len(rows), "open": sum(1 for r in rows if not r["closed"]), "rows": rows}


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    for q in (
        DayBookReport(query_bus), GstReport(query_bus), AdherenceReport(query_bus),
        ReceivablesReport(query_bus), PayablesReport(query_bus), ExpiryReport(query_bus),
        SchemeMarginReport(query_bus), RegisterReport(query_bus), SalesByProductReport(query_bus),
    ):
        query_bus.register(q)
