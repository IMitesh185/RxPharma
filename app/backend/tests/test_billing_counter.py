import json

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode
from rxpharma.kernel.event_store import EventStore


def test_cash_sale_roundtrip_fefo_and_total(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="s1")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 2}, correlation="a1"))

    view = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert view["status"] == "open"
    assert len(view["lines"]) == 1
    assert view["lines"][0]["batchId"] == "batch-dolo-a"   # FEFO default
    assert view["total"] == 610                            # 2 tablets * (3050 / 10)

    r = cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="set1"))
    assert r.result["total"] == 610
    assert qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data["status"] == "settled"


def test_park_resume_no_cross_contamination(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    s1 = cb.dispatch(Command(name="sale.start", payload={}, correlation="p-s1")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": s1, "medId": "prod-dolo", "qty": 1}, correlation="p-a1"))
    cb.dispatch(Command(name="sale.park", payload={"saleId": s1}, correlation="p-park1"))

    s2 = cb.dispatch(Command(name="sale.start", payload={}, correlation="p-s2")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine",
                        payload={"saleId": s2, "medId": "prod-alprax", "qty": 1, "patient": "Ravi", "prescriber": "Dr. X"},
                        correlation="p-a2"))

    parked = qb.dispatch(Query(name="sale.getParked", params={})).data
    assert len(parked) == 1 and parked[0]["saleId"] == s1
    assert parked[0]["lines"][0]["medId"] == "prod-dolo"   # untouched by the second sale

    cb.dispatch(Command(name="sale.resume", payload={"saleId": s1}, correlation="p-res1"))
    v1 = qb.dispatch(Query(name="sale.getSale", params={"id": s1})).data
    assert v1["status"] == "open" and v1["lines"][0]["medId"] == "prod-dolo"


def test_same_otc_medicine_merges_into_one_line(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="m-s1")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 1}, correlation="m-a1"))
    r = cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 1}, correlation="m-a2"))
    assert r.result.get("merged") is True

    view = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert len(view["lines"]) == 1                 # one row, not two
    assert view["lines"][0]["qty"] == 2            # quantities summed
    assert view["total"] == 610                    # 2 tablets * (3050 / 10)

    board = qb.dispatch(Query(name="sale.getCounters", params={})).data
    row = next(b for b in board if b["saleId"] == sid)
    assert row["itemCount"] == 2                    # board counts total units


def test_scheduled_lines_do_not_merge(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="ms-s1")).result["saleId"]
    for k in range(2):
        cb.dispatch(Command(
            name="sale.addLine",
            payload={"saleId": sid, "medId": "prod-alprax", "qty": 1, "patient": "Ravi", "prescriber": "Dr. X"},
            correlation=f"ms-a{k}",
        ))
    view = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert len(view["lines"]) == 2                 # H1 kept separate (each is its own register entry)


def test_loose_units_priced_per_tablet(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="loose-s")).result["saleId"]
    # Dolo 650 is a strip of 10 at MRP 3050 -> a tablet is 305; sell 3 loose tablets
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 3}, correlation="loose-a"))
    line = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data["lines"][0]
    assert line["packSize"] == 10 and line["qty"] == 3
    view = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert view["total"] == 915                    # round(3 * 3050 / 10) = 915 (Rs 9.15), exact paise

    # settling takes 3 tablets off the shelf (base units), not 3 strips
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="loose-x"))
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data["qty"] == 97


def test_strip_quantity_can_be_changed_to_tabs_and_line_removed(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="unit-s")).result["saleId"]
    cb.dispatch(Command(
        name="sale.addLine",
        payload={"saleId": sid, "medId": "prod-dolo", "qty": 2, "unit": "strip"},
        correlation="unit-a",
    ))

    view = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert view["lines"][0]["qty"] == 20             # inventory remains in base units
    assert view["lines"][0]["saleUnit"] == "strip"
    assert view["lines"][0]["displayQty"] == 2
    assert view["total"] == 6100

    line_id = view["lines"][0]["lineId"]
    cb.dispatch(Command(
        name="sale.setLineQuantity",
        payload={"saleId": sid, "lineId": line_id, "qty": 3, "unit": "tab"},
        correlation="unit-q",
    ))
    changed = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert changed["lines"][0]["qty"] == 3
    assert changed["lines"][0]["saleUnit"] == "tab"
    assert changed["lines"][0]["displayQty"] == 3
    assert changed["total"] == 915

    cb.dispatch(Command(
        name="sale.removeLine",
        payload={"saleId": sid, "lineId": line_id},
        correlation="unit-r",
    ))
    assert qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data["lines"] == []


def test_discounts_roundoff_and_settlement_share_one_total(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="disc-s")).result["saleId"]
    cb.dispatch(Command(
        name="sale.addLine",
        payload={"saleId": sid, "medId": "prod-dolo", "qty": 4, "unit": "tab"},
        correlation="disc-a",
    ))
    line_id = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data["lines"][0]["lineId"]
    cb.dispatch(Command(
        name="sale.setLineDiscount",
        payload={"saleId": sid, "lineId": line_id, "amount": 20},
        correlation="disc-line",
    ))
    cb.dispatch(Command(
        name="sale.setBillDiscount",
        payload={"saleId": sid, "mode": "percent", "value": 1000},
        correlation="disc-bill",
    ))
    cb.dispatch(Command(
        name="sale.setRoundOff",
        payload={"saleId": sid, "increment": 100},
        correlation="disc-round",
    ))

    view = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert view["gross"] == 1220
    assert view["itemDiscount"] == 20
    assert view["billDiscount"] == 120
    assert view["roundOff"] == 20
    assert view["total"] == 1100

    settled = cb.dispatch(Command(
        name="sale.settle",
        payload={"saleId": sid, "method": "cash"},
        correlation="disc-settle",
    ))
    assert settled.result["total"] == view["total"]
    assert qb.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data["qty"] == 96


def test_percentage_override_replaces_customer_discount_and_tracks_quantity(seeded):
    commands, queries = seeded["command_bus"], seeded["query_bus"]
    sale_id = commands.dispatch(Command(name="sale.start", payload={}, correlation="override-start")).result["saleId"]
    commands.dispatch(Command(name="sale.addLine", payload={
        "saleId": sale_id, "medId": "prod-dolo", "qty": 1, "unit": "strip",
    }, correlation="override-add"))

    def view():
        return queries.dispatch(Query(name="sale.getSale", params={"id": sale_id})).data

    initial = view()
    assert initial["total"] == initial["gross"] == 3050
    assert initial["billDiscountValue"] == 0
    line_id = initial["lines"][0]["lineId"]
    commands.dispatch(Command(name="sale.setBillDiscount", payload={
        "saleId": sale_id, "mode": "percent", "value": 1500,
    }, correlation="override-customer"))
    commands.dispatch(Command(name="sale.setLineDiscount", payload={
        "saleId": sale_id, "lineId": line_id, "mode": "percent", "value": 8000,
    }, correlation="override-special"))
    discounted = view()
    assert discounted["total"] == 610
    assert discounted["discountTotal"] == 2440
    assert discounted["lines"][0]["lineTotal"] == 610
    assert discounted["lines"][0]["discountMode"] == "percent"
    commands.dispatch(Command(name="sale.setLineQuantity", payload={
        "saleId": sale_id, "lineId": line_id, "qty": 2, "unit": "strip",
    }, correlation="override-quantity"))
    assert view()["total"] == 1220
    commands.dispatch(Command(name="sale.setLineDiscount", payload={
        "saleId": sale_id, "lineId": line_id, "mode": "percent", "value": 0,
    }, correlation="override-zero"))
    assert view()["total"] == 6100
    commands.dispatch(Command(name="sale.setLineDiscount", payload={
        "saleId": sale_id, "lineId": line_id, "mode": "inherit",
    }, correlation="override-inherit"))
    restored = view()
    assert restored["total"] == 5185
    assert sum(line["lineTotal"] for line in restored["lines"]) == restored["total"]
    settled = commands.dispatch(Command(name="sale.settle", payload={
        "saleId": sale_id, "method": "paid",
    }, correlation="override-settle"))
    assert settled.result["total"] == restored["total"]


def test_bill_adjustment_is_separate_from_discounts_and_survives_reopening(seeded):
    commands, queries = seeded["command_bus"], seeded["query_bus"]
    sale_id = commands.dispatch(Command(name="sale.start", payload={}, correlation="adjust-start")).result["saleId"]
    commands.dispatch(Command(name="sale.addLine", payload={
        "saleId": sale_id, "medId": "prod-dolo", "qty": 1, "unit": "strip",
    }, correlation="adjust-add"))
    commands.dispatch(Command(name="sale.setBillDiscount", payload={
        "saleId": sale_id, "mode": "percent", "value": 1000,
    }, correlation="adjust-discount"))
    assert queries.dispatch(Query(name="sale.getSale", params={"id": sale_id})).data["adjustment"] == 0
    commands.dispatch(Command(name="sale.setAdjustment", payload={
        "saleId": sale_id, "amount": 500,
    }, correlation="adjust-amount"))
    commands.dispatch(Command(name="sale.park", payload={"saleId": sale_id}, correlation="adjust-park"))
    commands.dispatch(Command(name="sale.resume", payload={"saleId": sale_id}, correlation="adjust-resume"))
    view = queries.dispatch(Query(name="sale.getSale", params={"id": sale_id})).data
    assert view["gross"] == 3050
    assert view["discountTotal"] == 305
    assert view["adjustment"] == 500
    assert view["total"] == 2245
    assert view["lines"][0]["lineTotal"] == 2745
    board = queries.dispatch(Query(name="sale.getCounters", params={})).data
    assert next(row for row in board if row["saleId"] == sale_id)["total"] == 2245
    assert queries.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data["qty"] == 100
    settled = commands.dispatch(Command(name="sale.settle", payload={
        "saleId": sale_id, "method": "paid",
    }, correlation="adjust-settle"))
    assert settled.result["total"] == 2245
    assert queries.dispatch(Query(name="sale.getSale", params={"id": sale_id})).data["adjustment"] == 500
    assert queries.dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data["qty"] == 90
    with seeded["db"].session() as session:
        event = next(event for event in EventStore.stream(session, "sale", sale_id) if event.type == "SaleSettled")
        payload = json.loads(event.payload)
    assert payload["adjustment"] == 500 and payload["total"] == 2245


@pytest.mark.parametrize("amount", [-1, 3051])
def test_bill_adjustment_rejects_negative_or_excess_amounts(seeded, amount):
    commands, queries = seeded["command_bus"], seeded["query_bus"]
    sale_id = commands.dispatch(Command(name="sale.start", payload={}, correlation="invalid-adjust-start")).result["saleId"]
    commands.dispatch(Command(name="sale.addLine", payload={
        "saleId": sale_id, "medId": "prod-dolo", "qty": 1, "unit": "strip",
    }, correlation="invalid-adjust-add"))
    with pytest.raises(DomainRejection) as raised:
        commands.dispatch(Command(name="sale.setAdjustment", payload={"saleId": sale_id, "amount": amount}, correlation="invalid-adjust"))
    assert raised.value.code == ErrorCode.VALIDATION_FAILED
    assert queries.dispatch(Query(name="sale.getSale", params={"id": sale_id})).data["total"] == 3050


def test_adjustment_replaces_clears_and_does_not_allow_bill_edits_to_overdraw_it(seeded):
    commands, queries = seeded["command_bus"], seeded["query_bus"]
    sale_id = commands.dispatch(Command(name="sale.start", payload={}, correlation="replace-adjust-start")).result["saleId"]
    added = commands.dispatch(Command(name="sale.addLine", payload={
        "saleId": sale_id, "medId": "prod-dolo", "qty": 2, "unit": "strip",
    }, correlation="replace-adjust-add"))
    line_id = added.result["lineId"]
    for index, amount in enumerate([1000, 4000]):
        result = commands.dispatch(Command(name="sale.setAdjustment", payload={"saleId": sale_id, "amount": amount}, correlation=f"replace-adjust-{index}"))
        assert result.result["total"] == 6100 - amount
    for name, payload in [
        ("sale.setLineQuantity", {"lineId": line_id, "qty": 1, "unit": "strip"}),
        ("sale.removeLine", {"lineId": line_id}),
        ("sale.setLineDiscount", {"lineId": line_id, "mode": "percent", "value": 8000}),
        ("sale.setBillDiscount", {"mode": "percent", "value": 8000}),
    ]:
        with pytest.raises(DomainRejection):
            commands.dispatch(Command(name=name, payload={"saleId": sale_id, **payload}, correlation=f"overdraw-{name}"))
        assert queries.dispatch(Query(name="sale.getSale", params={"id": sale_id})).data["total"] == 2100
    cleared = commands.dispatch(Command(name="sale.setAdjustment", payload={"saleId": sale_id, "amount": 0}, correlation="clear-adjust"))
    assert cleared.result["total"] == 6100
    commands.dispatch(Command(name="sale.setAdjustment", payload={"saleId": sale_id, "amount": 6100}, correlation="full-adjust"))
    settled = commands.dispatch(Command(name="sale.settle", payload={"saleId": sale_id, "method": "paid"}, correlation="free-adjust"))
    assert settled.result["total"] == 0
    with pytest.raises(DomainRejection):
        commands.dispatch(Command(name="sale.setAdjustment", payload={"saleId": sale_id, "amount": 0}, correlation="closed-adjust"))
