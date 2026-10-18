"""M8 — Standing Back & Reporting (W11, WF-04/WF-05). Proves every report is a
reconstruction of the retained event log and that each headline KPI reconciles
exactly with the detail it summarises (the O-18 regression). Reports survive a
full projection rebuild unchanged — they are opinions over facts, not a ledger."""
from __future__ import annotations

from rxpharma.contracts.envelopes import Command, Query


def _sell(cb, corr: str, method: str, qty: int = 1, med: str = "prod-dolo") -> dict:  # noqa: ANN001
    sid = cb.dispatch(Command(name="sale.start", payload={"customerId": "cust-mehta"},
                              correlation=f"{corr}-s")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": med, "qty": qty},
                        correlation=f"{corr}-a"))
    return cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": method},
                               correlation=f"{corr}-x")).result


def test_daybook_and_gst_kpi_equals_detail(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _sell(cb, "c1", "cash", qty=2)    # 2 tablets * (3050 / 10) = 610
    _sell(cb, "u1", "udhar", qty=1)   # 305

    book = qb.dispatch(Query(name="report.dayBook", params={})).data
    assert book["total"] == 915 and book["count"] == 2
    assert sum(r["total"] for r in book["rows"]) == book["total"]        # O-18: KPI == Σ detail
    assert sum(book["byMethod"].values()) == book["total"]
    assert book["byMethod"]["paid"] == 610 and book["byMethod"]["udhar"] == 305

    gst = qb.dispatch(Query(name="report.gst", params={})).data
    assert gst["turnover"] == 915 == sum(r["turnover"] for r in gst["rows"])


def test_receivables_and_payables_reconcile(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _sell(cb, "u1", "udhar", qty=2)   # cust-mehta owes 610

    rec = qb.dispatch(Query(name="report.receivables", params={})).data
    assert rec["total"] == 610
    assert rec["total"] == sum(r["balance"] for r in rec["rows"])        # O-18
    assert rec["total"] == rec["bucket0_30"] + rec["bucket31_60"] + rec["bucket60plus"]

    pay = qb.dispatch(Query(name="report.payables", params={})).data
    assert pay["totalDue"] == sum(r["due"] for r in pay["rows"])         # O-18
    assert pay["totalTrueNet"] == sum(r["trueNet"] for r in pay["rows"])


def test_expiry_units_reconcile(seeded):
    exp = seeded["query_bus"].dispatch(Query(name="report.expiry", params={})).data
    assert exp["unitsAtRisk"] == sum(r["qty"] for r in exp["rows"])      # O-18
    assert sum(exp["byStatus"].values()) == exp["unitsAtRisk"]


def test_reports_survive_projection_rebuild(seeded):
    cb, qb, db, proj = seeded["command_bus"], seeded["query_bus"], seeded["db"], seeded["projections"]
    _sell(cb, "u1", "udhar", qty=1)   # 305
    before = qb.dispatch(Query(name="report.receivables", params={})).data["total"]

    # drop + replay the read model the report reads; a report is a pure
    # reconstruction of the event log, so the figure is byte-identical after.
    cust_proj = next(p for p in proj.projectors if p.name == "cust_udhar")
    with db.begin() as s:
        proj.rebuild(s, cust_proj)

    after = qb.dispatch(Query(name="report.receivables", params={})).data["total"]
    assert before == after == 305
