from collections import Counter

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection
from rxpharma.contracts.printing import default_layout
from rxpharma.contexts.printing.renderer import render_bill, sample_bill
from test_print_settings import settings, save
from test_saved_bills import save_bill


def test_preprinted_omits_stationery_and_internal_values():
    document = sample_bill({"name": "TEST PHARMACY", "address": "Private header"})
    layout = default_layout(True).model_dump()
    layout["background"] = "data:image/png;base64,AAAA"
    output = render_bill(document, layout, "preprinted")
    assert "TEST PHARMACY" not in output["html"]
    assert "Private header" not in output["html"]
    assert "data:image/png" not in output["html"]
    assert "Sample Customer" in output["html"]
    assert "Dolo 650" in output["html"]
    assert "TEST PHARMACY" in render_bill(document, layout, "plain")["html"]
    assert "data:image/png" in render_bill(document, layout, "plain", preview=True)["html"]


def test_long_bills_paginate_inside_the_medicine_region():
    document = sample_bill({"name": "Medical"})
    document["lines"] *= 12
    result = render_bill(document, default_layout().model_dump())
    assert result["pages"] > 1
    assert result["html"].count('data-column="name"') == 60
    assert result["html"].count('data-field="total"') == 1
    assert result["html"].count('data-field="billNo"') == result["pages"]
    assert "1/" in result["html"]


def test_text_is_escaped_and_overflow_is_reported():
    document = sample_bill({"name": "Medical"})
    document["customerName"] = "<script>alert(1)</script>"
    output = render_bill(document, default_layout().model_dump())
    assert "<script>" not in output["html"]
    assert "&lt;script&gt;" in output["html"]
    document["customerName"] = "Very long customer " * 50
    with pytest.raises(ValueError, match="Customer"):
        render_bill(document, default_layout().model_dump())


def test_reprint_has_no_stock_events_and_uses_frozen_bill_and_layout(seeded):
    value = settings(seeded)
    value["pharmacy"]["name"] = "Medical"
    value["printing"]["plainPaperEnabled"] = True
    current = save(seeded, value, "print-config")
    sale_id, saved = save_bill(seeded, "reprint")
    commands, queries = seeded["command_bus"], seeded["query_bus"]
    initial_stock = queries.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data["qty"]
    first = commands.dispatch(Command(name="printing.request", payload={"saleId": sale_id}, correlation="print-1"))
    assert first.result["mode"] == "preprinted"
    before = queries.dispatch(Query(name="printing.getOutput", params={"jobId": first.result["jobId"]})).data
    replay = commands.dispatch(Command(name="printing.request", payload={"saleId": sale_id}, correlation="print-1"))
    assert replay.result["jobId"] == first.result["jobId"]
    second = commands.dispatch(Command(name="printing.request", payload={"saleId": sale_id, "mode": "plain"}, correlation="print-2"))
    assert second.result["billNo"] == saved.result["billNo"]
    current["printing"]["preprinted"]["fields"][0]["x"] -= 1
    save(seeded, current, "print-config-after")
    after = queries.dispatch(Query(name="printing.getOutput", params={"jobId": first.result["jobId"]})).data
    assert before["html"] == after["html"]
    assert queries.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data["qty"] == initial_stock
    assert len(queries.dispatch(Query(name="printing.listBills", params={})).data) == 1


def test_plain_paper_is_refused_until_enabled_and_bill_must_be_saved(seeded):
    value = settings(seeded)
    value["pharmacy"]["name"] = "Medical"
    save(seeded, value, "restricted-config")
    sale_id, _ = save_bill(seeded, "restricted")
    with pytest.raises(DomainRejection, match="Plain Paper"):
        seeded["command_bus"].dispatch(Command(name="printing.request", payload={"saleId": sale_id, "mode": "plain"}, correlation="no-plain"))
    with pytest.raises(DomainRejection, match="Save the bill"):
        seeded["command_bus"].dispatch(Command(name="printing.request", payload={"saleId": "missing"}, correlation="no-bill"))


def test_desktop_ui_shares_the_api_origin_without_allowing_file_origins(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from rxpharma import api

    assets = tmp_path / "frontend"
    assets.mkdir()
    (assets / "index.html").write_text("<!doctype html><title>RxPharma</title>", encoding="utf-8")
    monkeypatch.setattr(api, "FRONTEND_DIR", assets)
    application = api.create_app(f"sqlite:///{(tmp_path / 'desktop.db').as_posix()}")
    with TestClient(application) as local:
        assert local.get("/app/").status_code == 200
        assert "RxPharma" in local.get("/app/index.html").text
        assert local.options("/query", headers={"Origin": "null", "Access-Control-Request-Method": "POST"}).status_code == 400
    with TestClient(application, base_url="https://shop.local", client=("192.168.1.44", 51000)) as remote:
        assert remote.get("/app/").status_code == 403
        assert remote.get("/printing/output/missing").status_code == 403
        assert remote.post("/printing/preview", json={}).status_code == 403


def test_reprints_survive_restart_and_rebuild_without_charging_stock_or_udhar(seeded, db_url):
    from rxpharma.api import build_container
    from rxpharma.kernel.event_store import EventStore

    current = settings(seeded)
    current["pharmacy"]["name"] = "Saved Medical"
    save(seeded, current, "retained-settings")
    commands, queries = seeded["command_bus"], seeded["query_bus"]
    sale_id = commands.dispatch(Command(name="sale.start", payload={"customerId": "cust-mehta"}, correlation="retained-start")).result["saleId"]
    commands.dispatch(Command(name="sale.addLine", payload={"saleId": sale_id, "medId": "prod-alprax", "qty": 2,
        "patient": "Mrs. Mehta", "prescriber": "Dr. Rao"}, correlation="retained-line"))
    saved = commands.dispatch(Command(name="sale.settle", payload={"saleId": sale_id, "method": "udhar", "saveOnly": True}, correlation="retained-save"))
    document = queries.dispatch(Query(name="printing.getBill", params={"billNo": saved.result["billNo"]})).data
    with seeded["db"].session() as session:
        before = Counter(event.type for event in EventStore.all_ordered(session))
    for index, status in enumerate(("failed", "cancelled", "submitted")):
        job = commands.dispatch(Command(name="printing.request", payload={"saleId": sale_id}, correlation=f"retained-print-{index}")).result
        commands.dispatch(Command(name="printing.report", payload={"jobId": job["jobId"], "status": status}, correlation=f"retained-report-{index}"))
    restarted = build_container(db_url)
    with restarted["db"].begin() as session:
        for projector in restarted["projections"].projectors:
            if projector.name in {"bil_saved_bills", "prn_settings", "prn_output_requests"}:
                restarted["projections"].rebuild(session, projector)
    queries = restarted["query_bus"]
    assert queries.dispatch(Query(name="printing.getBill", params={"saleId": sale_id})).data == document
    history = queries.dispatch(Query(name="printing.getHistory", params={"saleId": sale_id})).data
    assert {row["status"] for row in history} == {"failed", "cancelled", "submitted"}
    assert queries.dispatch(Query(name="inventory.getBatch", params={"id": "batch-alprax"})).data["qty"] == 48
    assert queries.dispatch(Query(name="customer.get", params={"id": "cust-mehta"})).data["udharBalance"] == 1700
    with restarted["db"].session() as session:
        after = Counter(event.type for event in EventStore.all_ordered(session))
    for event_type in ("SaleSettled", "StockDecremented", "UdharExtended", "ScheduledRegisterEntryClosed"):
        assert after[event_type] == before[event_type]
    _, next_bill = save_bill(restarted, "after-restart")
    assert int(next_bill.result["billNo"].split("-")[-1]) == int(document["billNo"].split("-")[-1]) + 1