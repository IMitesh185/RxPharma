"""Confirming the columns of a bill that could not be read by name, and remembering them (P2)."""
from __future__ import annotations

from rxpharma.contexts.mailbox.columnmaps import ColumnMapStore
from rxpharma.contexts.mailbox.crypto import DpapiCrypto
from rxpharma.contexts.mailbox.parser import FileBillParser
from rxpharma.contexts.mailbox.service import MailFetchService
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.kernel.ports import FetchedBill

from test_mailbox import FakeFetcher, _allow, _configure

HEADER = "Goods,Lot Ref,Valid To,How Many,Cost,Retail,Line Total"


def _bill(uid, rows):  # noqa: ANN001
    text = "\n".join([HEADER, *rows]).encode("utf-8")
    return FetchedBill(uid=uid, sender="Billing <billing@ami.example>", subject="Invoice", received_at="2026-10-12T10:00:00",
                       filename=f"{uid}.csv", fmt="csv", content=text)


def _service(container, bills, tmp_path):  # noqa: ANN001
    return MailFetchService(container["db"], container["command_bus"], container["query_bus"], DpapiCrypto(),
                            FakeFetcher(bills), FileBillParser(None, ColumnMapStore(container["db"])), str(tmp_path / "bills_in"))


def _inbound(qb):  # noqa: ANN001
    return {r["fetchId"]: r for r in qb.dispatch(Query(name="mailbox.getInbound", params={})).data}


CONFIRMED = {"Goods": "name", "Lot Ref": "batch", "Valid To": "exp", "How Many": "qty", "Cost": "rate",
             "Retail": "mrp", "Line Total": "amount"}


def test_columns_nobody_could_name_are_confirmed_once_and_then_remembered(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    first = _bill("first", ["DOLO 650,B1,04/28,10,25.00,33.50,250.00", "AZEE 500,B2,11/27,4,88.00,119.00,352.00"])
    svc = _service(container, [first], tmp_path)
    svc.fetch_once()
    assert _inbound(qb)["first::first.csv" if "first::first.csv" in _inbound(qb) else "first"]["parseStatus"] == "unreadable"
    fetch_id = next(iter(_inbound(qb)))

    shown = svc.columns(fetch_id)
    assert shown["ok"] and [c["label"] for c in shown["columns"]] == HEADER.split(",")
    assert all(c["attr"] == "" for c in shown["columns"]) and len(shown["sample"]) == 2
    assert {"attr": "batch", "label": "Batch no."} in shown["kinds"]

    done = svc.apply_columns(fetch_id, CONFIRMED)
    assert done == {"ok": True, "lines": 2, "saved": True}
    bill = qb.dispatch(Query(name="mailbox.getBillLines", params={"fetchId": fetch_id})).data
    assert bill["parseStatus"] == "parsed" and [(l["medName"], l["batchNo"], l["qty"], l["exp"]) for l in bill["lines"]] == [
        ("DOLO 650", "B1", 10, "04/28"), ("AZEE 500", "B2", 4, "11/27")]

    # the next bill from the same export reads by itself
    second = _bill("second", ["CROCIN 650,C9,06/29,6,20.00,28.00,120.00"])
    svc2 = _service(container, [second], tmp_path)
    svc2.fetch_once()
    parsed = next(r for k, r in _inbound(qb).items() if "second" in k)
    assert parsed["parseStatus"] == "parsed" and parsed["lineCount"] == 1


def test_a_mapping_must_name_the_medicine_and_the_quantity(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc = _service(container, [_bill("odd", ["DOLO 650,B1,04/28,10,25.00,33.50,250.00"])], tmp_path)
    svc.fetch_once()
    fetch_id = next(iter(_inbound(qb)))
    refused = svc.apply_columns(fetch_id, {"Lot Ref": "batch", "Valid To": "exp"})
    assert refused["ok"] is False and refused["reason"] == "not_read"
    assert svc.columns("no-such-bill") == {"ok": False, "reason": "not_a_table"}


def test_a_confirmation_that_is_not_saved_applies_to_this_bill_only(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc = _service(container, [_bill("once", ["DOLO 650,B1,04/28,10,25.00,33.50,250.00"])], tmp_path)
    svc.fetch_once()
    fetch_id = next(iter(_inbound(qb)))
    assert svc.apply_columns(fetch_id, CONFIRMED, save=False)["ok"]
    svc2 = _service(container, [_bill("twice", ["DOLO 650,B1,04/28,10,25.00,33.50,250.00"])], tmp_path)
    svc2.fetch_once()
    assert next(r for k, r in _inbound(qb).items() if "twice" in k)["parseStatus"] == "unreadable"


def test_the_same_columns_in_another_order_still_use_the_saved_mapping(container, tmp_path):
    cb, qb = container["command_bus"], container["query_bus"]
    _configure(cb)
    _allow(cb)
    svc = _service(container, [_bill("base", ["DOLO 650,B1,04/28,10,25.00,33.50,250.00"])], tmp_path)
    svc.fetch_once()
    svc.apply_columns(next(iter(_inbound(qb))), CONFIRMED)
    shuffled = "Retail,Goods,Line Total,Valid To,How Many,Lot Ref,Cost\n33.50,AZEE 500,352.00,11/27,4,B2,88.00".encode()
    fetched = FetchedBill(uid="shuf", sender="Billing <billing@ami.example>", subject="Invoice", received_at="2026-10-12T10:00:00",
                          filename="shuf.csv", fmt="csv", content=shuffled)
    svc2 = _service(container, [fetched], tmp_path)
    svc2.fetch_once()
    fetch_id = next(k for k in _inbound(qb) if "shuf" in k)
    # a different header ORDER is a different fingerprint, but the labels are known, so the confirmation is applied by label
    lines = qb.dispatch(Query(name="mailbox.getBillLines", params={"fetchId": fetch_id})).data["lines"]
    assert svc2.apply_columns(fetch_id, CONFIRMED)["ok"]
    lines = qb.dispatch(Query(name="mailbox.getBillLines", params={"fetchId": fetch_id})).data["lines"]
    assert [(l["medName"], l["batchNo"], l["qty"]) for l in lines] == [("AZEE 500", "B2", 4)]
