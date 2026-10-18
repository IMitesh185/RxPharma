"""The prescription ledger (tasks 8.2, 8.3): what a prescription says, and what has been dispensed against it."""
from __future__ import annotations

import pytest

from rxpharma.contexts.inventory.seed import seed_demo
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection

RX = "rx-record-0001"
H1 = "prod-alprax"           # an H1 medicine in the demo catalogue, 10 tablets a strip
OTC = "prod-dolo"


def _record(cb, tag="a", rx=RX, items=None, patient="Sunita Rao", prescriber="Dr Shah", issued="2026-10-10"):  # noqa: ANN001
    return cb.dispatch(Command(name="prescription.record", correlation=f"rx-rec-{tag}", payload={
        "prescriptionId": rx, "patient": patient, "prescriber": prescriber, "issuedOn": issued,
        "items": items or [{"medId": H1, "qty": 3, "unit": "strip"}]}))


def _fill(cb, tag, qty, rx=RX, med=H1, settle=True, patient="Sunita Rao", prescriber="Dr Shah", unit="tab"):  # noqa: ANN001
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation=f"rx-{tag}-s")).result["saleId"]
    payload = {"saleId": sid, "medId": med, "qty": qty, "unit": unit, "prescriptionId": rx}
    if med == H1:
        payload.update(patient=patient, prescriber=prescriber)
    cb.dispatch(Command(name="sale.addLine", payload=payload, correlation=f"rx-{tag}-a"))
    if not settle:
        return sid, None
    return sid, cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation=f"rx-{tag}-x")).result["billNo"]


def _ledger(qb, **params):  # noqa: ANN001
    return qb.dispatch(Query(name="prescription.getLedger", params=params)).data


@pytest.fixture
def shop(container):
    seed_demo(container)
    return container["command_bus"], container["query_bus"]


def test_a_prescription_is_recorded_with_what_was_prescribed_in_base_units(shop):
    cb, qb = shop
    _record(cb, items=[{"medId": H1, "qty": 3, "unit": "strip"}, {"medId": OTC, "qty": 15, "unit": "tab"}])
    [rx] = _ledger(qb, prescriptionId=RX)
    assert (rx["patient"], rx["prescriber"], rx["issuedOn"], rx["hasPhoto"]) == ("Sunita Rao", "Dr Shah", "2026-10-10", False)
    alprax, dolo = rx["items"]
    assert (alprax["prescribed"], alprax["packSize"], alprax["sold"], alprax["remaining"]) == (30, 10, 0, 30)     # 3 strips of 10
    assert (dolo["prescribed"], dolo["remaining"]) == (15, 15)


def test_a_partial_fill_shows_what_was_sold_and_what_is_left_and_only_a_settled_bill_counts(shop):
    cb, qb = shop
    _record(cb)
    sid, _ = _fill(cb, "p1", 1, unit="strip", settle=False)
    [item] = _ledger(qb, prescriptionId=RX)[0]["items"]
    assert (item["sold"], item["inOpenBills"], item["remaining"]) == (0, 10, 30)         # on a bill still open: not sold yet
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="rx-p1-x"))
    [item] = _ledger(qb, prescriptionId=RX)[0]["items"]
    assert (item["sold"], item["inOpenBills"], item["remaining"]) == (10, 0, 20)
    [fill] = item["fills"]
    assert fill["qty"] == 10 and fill["status"] == "settled" and fill["billNo"]


def test_a_second_visit_sees_the_earlier_fill_bill_by_bill(shop):
    cb, qb = shop
    _record(cb)
    _, first = _fill(cb, "v1", 10)
    _, second = _fill(cb, "v2", 10)
    [item] = _ledger(qb, patient="sunita  RAO", medId=H1)[0]["items"]                    # found by the patient, spelling and case aside
    assert (item["sold"], item["remaining"]) == (20, 10)
    assert [f["billNo"] for f in item["fills"]] == [first, second] and first != second


def test_selling_more_than_was_prescribed_is_allowed_and_flagged_never_refused(shop):
    cb, qb = shop
    _record(cb, items=[{"medId": H1, "qty": 10, "unit": "tab"}])
    _fill(cb, "o1", 10)
    _fill(cb, "o2", 5)                                                                   # nothing is enforced (plan D3/D4)
    [item] = _ledger(qb, prescriptionId=RX)[0]["items"]
    assert (item["sold"], item["remaining"], item["overFilled"]) == (15, -5, True)


def test_a_voided_or_removed_line_is_not_a_fill(shop):
    cb, qb = shop
    _record(cb)
    sid, _ = _fill(cb, "x1", 10, settle=False)
    cb.dispatch(Command(name="sale.void", payload={"saleId": sid, "reason": "customer left"}, correlation="rx-x1-void"))
    [item] = _ledger(qb, prescriptionId=RX)[0]["items"]
    assert (item["sold"], item["inOpenBills"], item["fills"]) == (0, 0, [])
    sid2, _ = _fill(cb, "x2", 5, med=OTC, settle=False)                                  # not on the prescription at all: no effect
    assert _ledger(qb, prescriptionId=RX)[0]["items"][0]["inOpenBills"] == 0
    line = cb.dispatch(Command(name="sale.addLine", correlation="rx-x2-b", payload={
        "saleId": sid2, "medId": OTC, "qty": 5, "prescriptionId": RX})).result["lineId"]
    cb.dispatch(Command(name="sale.removeLine", correlation="rx-x2-r", payload={"saleId": sid2, "lineId": line}))


def test_the_quantity_changed_on_the_open_bill_is_the_quantity_filled(shop):
    cb, qb = shop
    _record(cb, items=[{"medId": OTC, "qty": 30, "unit": "tab"}])
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="rx-q-s")).result["saleId"]
    line = cb.dispatch(Command(name="sale.addLine", correlation="rx-q-a", payload={
        "saleId": sid, "medId": OTC, "qty": 10, "prescriptionId": RX})).result["lineId"]
    cb.dispatch(Command(name="sale.setLineQuantity", correlation="rx-q-set", payload={"saleId": sid, "lineId": line, "qty": 20}))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="rx-q-x"))
    assert _ledger(qb, prescriptionId=RX)[0]["items"][0]["sold"] == 20


def test_a_line_dispensed_against_a_prescription_never_merges_into_another_row(shop):
    cb, qb = shop
    _record(cb, items=[{"medId": OTC, "qty": 30, "unit": "tab"}])
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="rx-m-s")).result["saleId"]
    first = cb.dispatch(Command(name="sale.addLine", correlation="rx-m-a1", payload={"saleId": sid, "medId": OTC, "qty": 5})).result
    second = cb.dispatch(Command(name="sale.addLine", correlation="rx-m-a2", payload={
        "saleId": sid, "medId": OTC, "qty": 5, "prescriptionId": RX})).result
    assert not second.get("merged") and second["lineId"] != first["lineId"]


def test_a_prescription_that_was_never_recorded_is_refused_not_silently_dropped(shop):
    cb, _ = shop
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="rx-n-s")).result["saleId"]
    with pytest.raises(DomainRejection, match="record it first"):
        cb.dispatch(Command(name="sale.addLine", correlation="rx-n-a", payload={
            "saleId": sid, "medId": OTC, "qty": 5, "prescriptionId": "rx-never-0001"}))


def test_recording_again_replaces_the_prescription_and_keeps_its_fills(shop):
    cb, qb = shop
    _record(cb, items=[{"medId": H1, "qty": 2, "unit": "strip"}])
    _fill(cb, "r1", 10)
    _record(cb, tag="b", items=[{"medId": H1, "qty": 4, "unit": "strip"}], prescriber="Dr Mehta")
    [rx] = _ledger(qb, prescriptionId=RX)
    assert rx["prescriber"] == "Dr Mehta" and len(rx["items"]) == 1
    assert (rx["items"][0]["prescribed"], rx["items"][0]["sold"], rx["items"][0]["remaining"]) == (40, 10, 30)


def test_a_prescription_must_name_a_real_medicine_or_a_name(shop):
    cb, _ = shop
    with pytest.raises(DomainRejection):
        _record(cb, tag="bad1", items=[{"medId": "prod-nope", "qty": 1}])
    with pytest.raises(DomainRejection):
        _record(cb, tag="bad2", items=[{"qty": 1}])
    ok = _record(cb, tag="named", rx="rx-record-0002", items=[{"medName": "Some New Syrup", "qty": 1, "unit": "unit"}])
    assert ok.result["items"] == 1


def test_the_photo_and_the_record_are_found_together(shop):
    cb, qb = shop
    _record(cb)
    assert _ledger(qb, prescriptionId=RX)[0]["hasPhoto"] is False
    cb.dispatch(Command(name="prescription.attach", correlation="rx-ph", payload={"prescriptionId": RX, "billNo": "B-1", "size": 100}))
    assert _ledger(qb, prescriptionId=RX)[0]["hasPhoto"] is True


def test_the_ledger_survives_a_rebuild_of_the_read_models(shop, container):
    cb, qb = shop
    _record(cb)
    _fill(cb, "b1", 10)
    projector = next(p for p in container["projections"].projectors if p.name == "rx_ledger")
    with container["db"].begin() as s:
        container["projections"].rebuild(s, projector)
    [item] = _ledger(qb, prescriptionId=RX)[0]["items"]
    assert (item["prescribed"], item["sold"]) == (30, 10)


def test_a_patient_with_two_prescriptions_sees_both_newest_first_and_can_narrow_by_medicine(shop):
    cb, qb = shop
    _record(cb, tag="o", rx="rx-old-000001", issued="2026-09-01", items=[{"medId": H1, "qty": 1, "unit": "strip"}])
    _record(cb, tag="n", rx="rx-new-000001", issued="2026-10-05", items=[{"medId": OTC, "qty": 10, "unit": "tab"}])
    assert [r["prescriptionId"] for r in _ledger(qb, patient="Sunita Rao")] == ["rx-new-000001", "rx-old-000001"]
    assert [r["prescriptionId"] for r in _ledger(qb, patient="Sunita Rao", medId=H1)] == ["rx-old-000001"]
    assert _ledger(qb, patient="Somebody Else") == []
