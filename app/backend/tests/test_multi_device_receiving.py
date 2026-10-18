"""One receiving bill, several devices.

A phone and the PC (or two phones) work on the same delivery at once. Neither may
silently overwrite what the other recorded, and Add to stock must take exactly the
bill the person was looking at, with every line said for.
"""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode

_EXP = "2028-04-30"


def _bill(cb, corr: str, lines: int = 2) -> tuple[str, list[str], str]:  # noqa: ANN001
    for i in range(lines):
        cb.dispatch(Command(name="inventory.catalogueProduct", correlation=f"{corr}-cat-{i}", payload={
            "productId": f"prod-{corr}-{i}", "brand": f"Med{corr}{i}", "molecule": "mol",
            "strength": f"{10 + i}mg", "form": "tablet"}))
    r = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"{corr}-imp", payload={
        "distributor": "Medico", "invoiceNo": f"INV-{corr}", "date": "2026-10-01",
        "lines": [{"medId": f"prod-{corr}-{i}", "medName": f"Med{corr}{i}", "orderedQty": 10,
                   "batchNo": f"B{i}", "exp": _EXP, "mrp": 1000, "rate": 700} for i in range(lines)]}))
    invoice_id, line_ids = r.result["invoiceId"], r.result["lineIds"]
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"{corr}-open",
                              payload={"invoiceId": invoice_id})).result["receiptId"]
    return invoice_id, line_ids, rid


def _verify(cb, corr, rid, line_id, qty=10, base=None, batch="B0"):  # noqa: ANN001
    payload = {"receiptId": rid, "lineId": line_id, "batchNo": batch, "exp": _EXP, "mrp": 1000, "receivedQty": qty}
    if base is not None:
        payload["baseVersion"] = base
    return cb.dispatch(Command(name="receiving.verifyLine", correlation=corr, payload=payload))


def _receipt(qb, rid):  # noqa: ANN001
    return qb.dispatch(Query(name="receiving.getReceipt", params={"id": rid})).data


def test_line_and_receipt_versions_move_with_each_confirmation(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _, (l1, l2), rid = _bill(cb, "ver")
    before = _receipt(qb, rid)
    assert [l["version"] for l in before["invoice"]["lines"]] == [0, 0]

    _verify(cb, "ver-v1", rid, l1)
    _verify(cb, "ver-v2", rid, l1, qty=9)
    after = _receipt(qb, rid)
    assert [l["version"] for l in after["invoice"]["lines"]] == [2, 0]
    assert after["version"] == before["version"] + 2


def test_an_edit_based_on_an_old_reading_of_the_line_is_refused(container):
    """The phone confirmed line 1 while the PC still showed the bill as it was;
    the PC's confirm must not wipe out what the phone recorded."""
    cb, qb = container["command_bus"], container["query_bus"]
    _, (l1, _), rid = _bill(cb, "stale")

    _verify(cb, "stale-phone", rid, l1, qty=8, base=0)              # phone: 8 arrived
    with pytest.raises(DomainRejection) as e:
        _verify(cb, "stale-pc", rid, l1, qty=10, base=0)            # PC still thinks version 0
    assert e.value.code == ErrorCode.STALE_VERSION
    line = _receipt(qb, rid)["invoice"]["lines"][0]
    assert line["receivedQty"] == 8                                  # the phone's count stands

    _verify(cb, "stale-pc-2", rid, l1, qty=10, base=1)              # after looking again
    assert _receipt(qb, rid)["invoice"]["lines"][0]["receivedQty"] == 10


def test_an_edit_without_a_version_still_works_as_before(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _, (l1, _), rid = _bill(cb, "nover")
    _verify(cb, "nover-1", rid, l1, qty=8)
    _verify(cb, "nover-2", rid, l1, qty=7)
    assert _receipt(qb, rid)["invoice"]["lines"][0]["receivedQty"] == 7


def test_add_to_stock_needs_every_line_said_for(container):
    """A line that did not arrive is checked with 0 - it is never just left out,
    whichever device presses Add to stock."""
    cb, qb = container["command_bus"], container["query_bus"]
    _, (l1, l2), rid = _bill(cb, "every")
    _verify(cb, "every-v1", rid, l1)
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.acceptGoods", correlation="every-a1", payload={"receiptId": rid}))
    assert e.value.code == ErrorCode.LINE_NOT_VERIFIED

    _verify(cb, "every-v2", rid, l2, qty=0, batch="B1")             # line 2 did not come
    r = cb.dispatch(Command(name="receiving.acceptGoods", correlation="every-a2", payload={"receiptId": rid}))
    assert [b["lineId"] for b in r.result["batches"]] == [l1]       # only what arrived became stock


def test_add_to_stock_takes_exactly_the_bill_that_was_on_screen(container):
    """The PC pressed Add to stock just as a phone confirmed one more line: the PC
    is told to look again rather than accepting a bill nobody reviewed."""
    cb, qb = container["command_bus"], container["query_bus"]
    _, (l1, l2), rid = _bill(cb, "seen")
    _verify(cb, "seen-v1", rid, l1)
    _verify(cb, "seen-v2", rid, l2, batch="B1")
    seen = _receipt(qb, rid)["version"]

    _verify(cb, "seen-phone", rid, l2, qty=9, batch="B1")           # phone corrects line 2
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.acceptGoods", correlation="seen-a1",
                            payload={"receiptId": rid, "expectedVersion": seen}))
    assert e.value.code == ErrorCode.STALE_VERSION

    now = _receipt(qb, rid)["version"]
    r = cb.dispatch(Command(name="receiving.acceptGoods", correlation="seen-a2",
                            payload={"receiptId": rid, "expectedVersion": now}))
    assert sorted(b["packs"] for b in r.result["batches"]) == [9, 10]       # strips on the bill
