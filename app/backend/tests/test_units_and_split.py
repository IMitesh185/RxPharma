"""Strict unit rule + batch allocation.

Stock is kept in tablets. A strip is tablets-per-strip tablets, a box is strips-per-box strips,
and the conversion happens once, in the system: receiving converts the bill's strips, selling
converts the spoken unit. A unit that cannot be converted safely is refused, never guessed.
A request that names batches is checked against what each holds and never completed from
another batch on its own."""
from __future__ import annotations

import pytest

from rxpharma.contexts.inventory.spoken import parse_request, plan_lines, resolve_quantity
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection


def _catalogue(cb, pid, brand, pack):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation=f"cat-{pid}", payload={
        "productId": pid, "brand": brand, "molecule": "telmisartan", "strength": "40mg",
        "form": "tablet", "pack": pack}))


def _receive(cb, pid, strips, batch, corr, mrp=11500):  # noqa: ANN001
    inv = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"i-{corr}", payload={
        "distributor": "D", "invoiceNo": f"INV-{corr}", "date": "2026-10-01", "source": "manual",
        "lines": [{"medId": pid, "medName": "X", "orderedQty": strips, "batchNo": batch,
                   "exp": "2028-04-30", "mrp": mrp, "rate": 8000}]}))
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"o-{corr}",
                              payload={"invoiceId": inv.result["invoiceId"]})).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyLine", correlation=f"v-{corr}", payload={
        "receiptId": rid, "lineId": inv.result["lineIds"][0], "batchNo": batch,
        "exp": "2028-04-30", "mrp": mrp, "receivedQty": strips}))
    acc = cb.dispatch(Command(name="receiving.acceptGoods", correlation=f"a-{corr}", payload={"receiptId": rid}))
    return acc.result["batches"][0]["batchId"]


def _held(qb, batch_id):  # noqa: ANN001
    return qb.dispatch(Query(name="inventory.getBatch", params={"id": batch_id})).data["qty"]


def _sale(cb, corr):  # noqa: ANN001
    return cb.dispatch(Command(name="sale.start", payload={}, correlation=f"s-{corr}")).result["saleId"]


# ---- receiving converts, selling converts ------------------------------------------------------

def test_strips_on_the_bill_become_tablets_in_stock_and_one_strip_sold_leaves_the_rest(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "telma", "Telma 40", "2x10")
    batch = _receive(cb, "telma", 10, "TMA1001", "u1")
    assert _held(qb, batch) == 100                                       # 10 strips x 10 tablets, not 10

    sid = _sale(cb, "u1")
    cb.dispatch(Command(name="sale.addLine", correlation="u1-l", payload={
        "saleId": sid, "medId": "telma", "batchId": batch, "qty": 1, "unit": "strip"}))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="u1-x"))
    assert _held(qb, batch) == 90                                        # was 0 before the unit fix


def test_a_box_is_strips_per_box_strips_and_the_pack_text_keeps_both_levels(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "telma", "Telma 40", "2x10")
    product = qb.dispatch(Query(name="inventory.getProduct", params={"id": "telma"})).data
    assert (product["packSize"], product["stripsPerBox"], product["packKnown"]) == (10, 2, True)

    batch = _receive(cb, "telma", 10, "TMA1001", "u2")
    sid = _sale(cb, "u2")
    cb.dispatch(Command(name="sale.addLine", correlation="u2-l", payload={
        "saleId": sid, "medId": "telma", "batchId": batch, "qty": 2, "unit": "box"}))
    line = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data["lines"][0]
    assert (line["qty"], line["displayQty"], line["saleUnit"]) == (40, 4, "strip")    # 2 boxes = 4 strips = 40 tablets


def test_a_box_is_refused_when_no_box_size_is_recorded(container):
    cb = container["command_bus"]
    _catalogue(cb, "telma10", "Telma 10", "10s")
    batch = _receive(cb, "telma10", 5, "TMB1001", "u3")
    sid = _sale(cb, "u3")
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="sale.addLine", correlation="u3-l", payload={
            "saleId": sid, "medId": "telma10", "batchId": batch, "qty": 1, "unit": "box"}))
    assert "box size" in str(e.value)


def test_an_unstated_pack_is_flagged_not_trusted(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "telma-blank", "Telma 80", "")
    product = qb.dispatch(Query(name="inventory.getProduct", params={"id": "telma-blank"})).data
    assert product["packKnown"] is False


def test_several_batches_are_added_together_or_not_at_all(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "telma", "Telma 40", "2x10")
    a = _receive(cb, "telma", 5, "TMA1001", "u4a")
    b = _receive(cb, "telma", 5, "TMA1002", "u4b")
    sid = _sale(cb, "u4")
    cb.dispatch(Command(name="sale.addLines", correlation="u4-ok", payload={"saleId": sid, "lines": [
        {"medId": "telma", "batchId": a, "qty": 5, "unit": "strip"},
        {"medId": "telma", "batchId": b, "qty": 3, "unit": "strip"}]}))
    lines = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data["lines"]
    assert sorted((ln["batchId"], ln["qty"]) for ln in lines) == sorted([(a, 50), (b, 30)])

    sid2 = _sale(cb, "u4b")
    with pytest.raises(DomainRejection):
        cb.dispatch(Command(name="sale.addLines", correlation="u4-bad", payload={"saleId": sid2, "lines": [
            {"medId": "telma", "batchId": a, "qty": 1, "unit": "strip"},
            {"medId": "telma", "batchId": "no-such-batch", "qty": 1, "unit": "strip"}]}))
    assert qb.dispatch(Query(name="sale.getSale", params={"id": sid2})).data["lines"] == []   # nothing half-added


def test_the_same_batch_twice_in_one_request_is_refused(container):
    cb = container["command_bus"]
    _catalogue(cb, "telma", "Telma 40", "2x10")
    a = _receive(cb, "telma", 5, "TMA1001", "u5")
    sid = _sale(cb, "u5")
    with pytest.raises(DomainRejection):
        cb.dispatch(Command(name="sale.addLines", correlation="u5-l", payload={"saleId": sid, "lines": [
            {"medId": "telma", "batchId": a, "qty": 1, "unit": "strip"},
            {"medId": "telma", "batchId": a, "qty": 1, "unit": "strip"}]}))


# ---- the conversion rule (no database) ----------------------------------------------------------

def test_resolve_quantity_rule():
    assert resolve_quantity("strip", 10, 10, 0)["base"] == 100
    assert resolve_quantity("tab", 3, 10, 0)["base"] == 3
    assert resolve_quantity("box", 2, 10, 2)["base"] == 40
    bare = resolve_quantity(None, 10, 15, 0)
    assert (bare["unit"], bare["base"], bare["assumed"]) == ("strip", 150, True)    # bare = strips for tablets
    assert resolve_quantity(None, 2, 1, 0)["unit"] == "unit"                        # syrup: whole units
    assert resolve_quantity("box", 1, 10, 0)["error"]                               # no box size: refused
    assert resolve_quantity("unit", 2, 10, 0)["error"]                              # "two packs" of tablets: refused
    assert resolve_quantity("box", 1, 1, 0)["error"]                                # a syrup has no box of strips


def test_parse_request_reads_quantity_unit_and_batch():
    r = parse_request("dolo 650 ten strips two four one one")
    assert r.name == "dolo 650" and [(s.qty, s.unit, s.batch) for s in r.segments] == [(10, "strip", "2 4 1 1")]
    r = parse_request("dolo 650 five strips 2405 five strips 2411")
    assert [(s.qty, s.batch) for s in r.segments] == [(5, "2405"), (5, "2411")]
    r = parse_request("telma 40 two boxes")
    assert r.segments[0].unit == "box" and r.segments[0].qty == 2
    r = parse_request("three strips of crocin 650")
    assert (r.name, r.segments[0].qty) == ("crocin 650", 3)
    r = parse_request("dolo 650 ten")                                 # no unit word: nothing after it is a batch
    assert r.segments[0].unit is None


# ---- allocation: product + quantity + batch -----------------------------------------------------

def _plan(seeded, text):  # noqa: ANN001
    res = seeded["query_bus"].dispatch(Query(name="inventory.interpretSpoken", params={"text": text})).data
    return res["candidates"][0]["plan"]


def test_a_named_batch_that_holds_enough_is_ready(seeded):
    plan = _plan(seeded, "dolo 650 ten strips 2405")                   # batch A holds 100 tablets = 10 strips
    assert plan["state"] == "ready"
    assert [(ln["base"], ln["batchState"]) for ln in plan["lines"]] == [(100, "unique")]


def test_a_named_batch_that_holds_less_is_short_and_is_not_topped_up_from_another(seeded):
    plan = _plan(seeded, "dolo 650 twelve strips 2405")                # 120 asked, 100 held
    assert plan["state"] == "short" and plan["shortBase"] == 20
    assert [ln["batchId"] for ln in plan["lines"]] == ["batch-dolo-a"]   # the other batch is not touched


def test_a_split_across_two_batches_is_ready(seeded):
    plan = _plan(seeded, "dolo 650 five strips 2405 five strips 2411")
    assert plan["state"] == "ready"
    assert sorted((ln["batchId"], ln["base"]) for ln in plan["lines"]) == [("batch-dolo-a", 50), ("batch-dolo-b", 50)]


def test_two_lines_on_one_batch_are_added_up_against_what_it_holds(seeded):
    plan = _plan(seeded, "dolo 650 six strips 2405 six strips 2405")   # 120 from a batch holding 100
    assert plan["state"] == "short" and plan["shortBase"] == 20


def test_no_batch_said_with_several_held_is_a_choice(seeded):
    assert _plan(seeded, "dolo 650 ten strips")["state"] == "choose"


def test_a_batch_that_is_not_held_is_unknown_not_mapped_to_the_nearest(seeded):
    plan = _plan(seeded, "dolo 650 ten strips 9999")
    assert plan["state"] == "unknown" and plan["lines"][0]["batchId"] is None


def test_a_single_held_batch_is_implied(seeded):
    plan = _plan(seeded, "alprax 0.5 two strips")
    assert plan["state"] == "ready" and plan["lines"][0]["batchState"] == "implied"


def test_units_that_cannot_be_converted_are_refused_in_the_plan(seeded):
    assert _plan(seeded, "dolo 650 two boxes 2405")["state"] == "unit_error"      # no box size recorded
    assert _plan(seeded, "dolo 650 two packs 2405")["state"] == "unit_error"      # "pack" is ambiguous for tablets


def test_bare_number_is_strips_for_tablets_and_says_so(seeded):
    res = seeded["query_bus"].dispatch(Query(name="inventory.interpretSpoken", params={"text": "dolo 650 ten"})).data
    line = res["candidates"][0]["plan"]["lines"][0]
    assert (line["unit"], line["base"], line["assumedUnit"]) == ("strip", 100, True)
