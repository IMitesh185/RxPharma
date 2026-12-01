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
    from sqlalchemy import select
    for ev in session.execute(select(EventRow).where(EventRow.type == "SaleSettled").order_by(EventRow.seq)).scalars():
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
    """report.gst — taxable turnover extract by day + underlying CA records (sales
    invoices, purchase invoices, supplier GSTINs, recorded tax details, purchase
    returns, debit/credit amendments, and pre-export completeness exceptions).
    Never invents tax rates or classifications; preparing an export does not mean
    a return has been filed."""
    name = "report.gst"

    def read(self, params: dict, session: Session) -> dict:
        from sqlalchemy import select
        from ..ledger import PurchaseLineRow
        from ..procurement import ProcDistributorRow
        from ..receiving.projectors import AmendmentRow, InvoiceLineRow, InvoiceRow

        frm, to = params.get("from"), params.get("to")
        by_day: dict[str, int] = {}
        total = count = 0
        sales_invoices: list[dict] = []
        for ev, p in _settled(session):
            d = ev.wall[:10]
            if (frm and d < frm) or (to and d > to):
                continue
            by_day[d] = by_day.get(d, 0) + p["total"]
            total += p["total"]
            count += 1
            doc = p.get("document") or {}
            sales_invoices.append({
                "saleId": p["saleId"],
                "billNo": p.get("billNo") or doc.get("billNo") or p["saleId"],
                "date": d,
                "customerName": doc.get("customerName") or p.get("customerId") or "Walk-in",
                "method": p.get("method", "paid"),
                "gross": int(p.get("gross") if p.get("gross") is not None else p["total"]),
                "discountTotal": int(p.get("itemDiscount") or 0) + int(p.get("billDiscount") or 0),
                "adjustment": int(p.get("adjustment") or 0),
                "roundOff": int(p.get("roundOff") or 0),
                "total": int(p["total"]),
                "lineCount": len(p.get("lines") or []),
            })
        rows = [{"date": d, "turnover": v} for d, v in sorted(by_day.items())]

        dist_gst = {
            d.name: (d.gst or "").strip().upper()
            for d in session.execute(select(ProcDistributorRow)).scalars()
        }
        inv_rows = list(session.execute(select(InvoiceRow).order_by(InvoiceRow.date.desc(), InvoiceRow.invoice_id.desc())).scalars())
        purchase_invoices: list[dict] = []
        exceptions: list[dict] = []
        purchase_total = 0
        in_range_inv_ids: set[str] = set()

        for inv in inv_rows:
            if (frm and inv.date < frm) or (to and inv.date > to):
                continue
            in_range_inv_ids.add(inv.invoice_id)
            plines = list(session.execute(
                select(PurchaseLineRow).where(PurchaseLineRow.invoice_id == inv.invoice_id)
            ).scalars())
            ilines = list(session.execute(
                select(InvoiceLineRow).where(InvoiceLineRow.invoice_id == inv.invoice_id)
            ).scalars())
            line_cnt = len(plines) or len(ilines)
            taxable_sum = sum(int(pl.taxable or (pl.rate * pl.ordered_qty)) for pl in plines) if plines else int(inv.amount or 0)
            missing_gst = sum(1 for pl in plines if int(pl.gst_bps or 0) <= 0)
            rec_gst_total: int | None = None
            if plines and any(int(pl.gst_bps or 0) > 0 for pl in plines):
                rec_gst_total = sum(
                    round((int(pl.taxable or (pl.rate * pl.ordered_qty)) * int(pl.gst_bps)) / 10000)
                    for pl in plines
                    if int(pl.gst_bps or 0) > 0
                )
            gstin = (inv.vendor_gstin or dist_gst.get(inv.distributor, "")).strip().upper()
            if inv.status == "accepted":
                purchase_total += int(inv.amount or 0)
            purchase_invoices.append({
                "invoiceId": inv.invoice_id,
                "invoiceNo": inv.invoice_no,
                "date": inv.date,
                "distributor": inv.distributor,
                "supplierGstin": gstin,
                "status": inv.status,
                "amount": int(inv.amount or 0),
                "taxableTotal": taxable_sum,
                "recordedGstTotal": rec_gst_total,
                "missingGstLines": missing_gst,
                "lineCount": line_cnt,
            })
            if inv.status != "accepted":
                exceptions.append({
                    "id": f"unaccepted-{inv.invoice_id}",
                    "severity": "error",
                    "kind": "unverified_purchase_bill",
                    "message": f"Purchase bill {inv.invoice_no} ({inv.distributor}) is '{inv.status}' — verify and accept goods before CA export.",
                    "route": "receiving",
                    "refId": inv.invoice_id,
                })
            else:
                if not gstin:
                    exceptions.append({
                        "id": f"nogstin-{inv.invoice_id}",
                        "severity": "warning",
                        "kind": "missing_supplier_gstin",
                        "message": f"Supplier '{inv.distributor}' (Bill {inv.invoice_no}) has no GSTIN recorded in distributor details.",
                        "route": "distributors",
                        "refId": inv.distributor,
                    })
                if missing_gst > 0:
                    exceptions.append({
                        "id": f"nogst-{inv.invoice_id}",
                        "severity": "warning",
                        "kind": "missing_line_gst",
                        "message": f"Purchase bill {inv.invoice_no} ({inv.distributor}) has {missing_gst} line(s) without a recorded GST rate (no rate is assumed).",
                        "route": "receiving",
                        "refId": inv.invoice_id,
                    })

        inv_map = {inv.invoice_id: inv for inv in inv_rows}
        line_map = {
            ln.line_id: ln.med_name
            for ln in session.execute(select(InvoiceLineRow)).scalars()
        }
        amend_rows = list(session.execute(select(AmendmentRow).order_by(AmendmentRow.id.desc())).scalars())
        amendments: list[dict] = []
        for am in amend_rows:
            if in_range_inv_ids and am.invoice_id not in in_range_inv_ids and (frm or to):
                continue
            inv_obj = inv_map.get(am.invoice_id)
            med_name = line_map.get(am.line_id, am.line_id)
            amendments.append({
                "amendmentId": am.amendment_id,
                "invoiceId": am.invoice_id,
                "invoiceNo": inv_obj.invoice_no if inv_obj else am.invoice_id,
                "distributor": inv_obj.distributor if inv_obj else "",
                "date": (am.at or "")[:10],
                "medName": med_name,
                "reason": am.reason,
                "amountChange": int(am.amount_change or 0),
                "taxableChange": int(am.taxable_change or 0),
                "noteRaised": bool(am.note_raised),
            })
            if not am.note_raised:
                exceptions.append({
                    "id": f"amend-{am.amendment_id}",
                    "severity": "warning",
                    "kind": "amendment_note_pending",
                    "message": f"Bill correction on {inv_obj.invoice_no if inv_obj else am.invoice_id} ({med_name}) has no debit/credit note raised yet.",
                    "route": "receiving",
                    "refId": am.invoice_id,
                })

        returns_list = self._q("inventory.getReturns") or []
        returns_and_credits: list[dict] = []
        return_credit_total = 0
        for r in returns_list:
            if r.get("status") == "accepted":
                return_credit_total += int(r.get("credit") or 0)
            returns_and_credits.append({
                "returnId": r["returnId"],
                "distributor": r.get("distributor", ""),
                "brand": r.get("brand", ""),
                "batchNo": r.get("batchNo", ""),
                "invoiceNo": r.get("invoiceNo", ""),
                "qty": int(r.get("qty") or 0),
                "acquisitionValue": int(r.get("acquisitionValue") or 0),
                "credit": int(r.get("credit") or 0),
                "status": r.get("status", ""),
                "creditNoteStatus": r.get("creditNoteStatus", ""),
            })
            if r.get("status") in ("prepared", "dispatched") or r.get("creditNoteStatus") == "expected":
                exceptions.append({
                    "id": f"ret-{r['returnId']}",
                    "severity": "warning",
                    "kind": "return_credit_pending",
                    "message": f"Return for {r.get('brand') or r['batchId']} ({r.get('distributor') or 'supplier'}) is '{r.get('status')}' — credit note not yet confirmed.",
                    "route": "returns",
                    "refId": r["returnId"],
                })

        return {
            "from": frm,
            "to": to,
            "turnover": total,
            "saleCount": count,
            "purchaseTotal": purchase_total,
            "purchaseCount": len(purchase_invoices),
            "returnCreditTotal": return_credit_total,
            "rows": rows,
            "salesInvoices": sales_invoices,
            "purchaseInvoices": purchase_invoices,
            "amendments": amendments,
            "returnsAndCredits": returns_and_credits,
            "exceptions": exceptions,
        }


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
        from sqlalchemy import select
        frm, to = params.get("from"), params.get("to")
        batch2product: dict[str, str] = {}
        for ev in session.execute(select(EventRow).where(EventRow.type == "BatchLotReceived").order_by(EventRow.seq)).scalars():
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
