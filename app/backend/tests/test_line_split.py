"""A bill line that arrives as more than one batch.

The distributor's paperwork says "Crocin x5, batch ABC-123", but four strips carry
that batch and the fifth carries another. On paper the pharmacist strikes the 5,
writes 4, and adds a handwritten line for the odd strip. These tests are that
correction, in the system: one line, several batches, every strip traceable to the
bill it came in on.
"""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode

_EXP = "2028-04-30"


def _corr(name: str) -> str:
    return f"split-{name}"


def _catalogue(cb, med_id="prod-split", brand="Crocin 650"):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation=_corr(f"cat-{med_id}"),
                        payload={"productId": med_id, "brand": brand, "molecule": "paracetamol",
                                 "strength": "650mg", "form": "tablet", "pack": "10s"}))
    return med_id


def _import(cb, med_id, ordered=5, gst=None):  # noqa: ANN001
    r = cb.dispatch(Command(name="receiving.importInvoice", correlation=_corr(f"inv-{med_id}-{ordered}"),
                            payload={"distributor": "AMI Enterprises", "invoiceNo": "2A/68334",
                                     "date": "2026-07-25",
                                     "lines": [{"medId": med_id, "medName": "Crocin 650",
                                                "orderedQty": ordered, "batchNo": "ABC-123",
                                                "exp": _EXP, "mrp": 3420, "rate": 2500, "gstRateBps": gst}]}))
    invoice_id, line_id = r.result["invoiceId"], r.result["lineIds"][0]
    r2 = cb.dispatch(Command(name="receiving.openReceipt", correlation=_corr(f"rcpt-{invoice_id}"),
                             payload={"invoiceId": invoice_id}))
    return invoice_id, line_id, r2.result["receiptId"]


def test_one_line_can_arrive_as_two_batches(container):
    """The core case: the bill names one batch, the goods carry two. Both must be
    recorded, or the odd strip sits on the shelf with no purchase bill behind it."""
    cb, qb = container["command_bus"], container["query_bus"]
    med = _catalogue(cb)
    invoice_id, line_id, receipt_id = _import(cb, med, ordered=5)

    cb.dispatch(Command(name="receiving.verifyLine", correlation=_corr("v2"), payload={
        "receiptId": receipt_id, "lineId": line_id,
        "batches": [
            {"batchNo": "ABC-123", "exp": _EXP, "mrp": 3420, "receivedQty": 4},
            {"batchNo": "XYZ-456", "exp": _EXP, "mrp": 3420, "receivedQty": 1},
        ],
    }))
    r = cb.dispatch(Command(name="receiving.acceptGoods", correlation=_corr("a2"),
                            payload={"receiptId": receipt_id}))

    assert len(r.result["batches"]) == 2                       # two lots from one line
    assert sorted(b["packs"] for b in r.result["batches"]) == [1, 4]           # strips on the bill
    assert sorted(b["qty"] for b in r.result["batches"]) == [10, 40]           # tablets in stock (10 a strip)

    lots = [qb.dispatch(Query(name="inventory.getBatch", params={"id": b["batchId"]})).data
            for b in r.result["batches"]]
    assert sorted(l["batchNo"] for l in lots) == ["ABC-123", "XYZ-456"]
    assert all(l["sourceInvoiceId"] == invoice_id for l in lots)   # both trace to this bill
    assert all(l["purchaseRate"] == 2500 for l in lots)
    assert all(l["effectivePurchaseCost"] is None for l in lots)

    line = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data["lines"][0]
    assert line["receivedQty"] == 5                            # the line total still reconciles
    assert [(b["batchNo"], b["receivedQty"]) for b in line["batches"]] == [
        ("ABC-123", 4), ("XYZ-456", 1),
    ]


@pytest.mark.parametrize("gst,expected", [(None, None), (0, 2500), (500, 2625), (1200, 2800)])
def test_effective_purchase_cost_uses_only_recorded_gst(container, gst, expected):
    commands, queries = container["command_bus"], container["query_bus"]
    product_id = _catalogue(commands)
    _, line_id, receipt_id = _import(commands, product_id, gst=gst)
    commands.dispatch(Command(name="receiving.verifyLine", correlation="cost-verify", payload={
        "receiptId": receipt_id, "lineId": line_id, "batchNo": "ABC-123", "exp": _EXP,
        "mrp": 3420, "receivedQty": 5,
    }))
    accepted = commands.dispatch(Command(name="receiving.acceptGoods", correlation="cost-accept",
                                         payload={"receiptId": receipt_id}))
    batch = queries.dispatch(Query(name="inventory.getBatch", params={
        "id": accepted.result["batches"][0]["batchId"],
    })).data
    assert batch["purchaseRateKnown"]
    assert batch["purchaseRate"] == 2500
    assert batch["purchaseGstBps"] == gst
    assert batch["effectivePurchaseCost"] == expected


def test_a_single_batch_line_still_works_unchanged(container):
    """The ordinary case must not have become harder: one batch, passed flat."""
    cb, qb = container["command_bus"], container["query_bus"]
    med = _catalogue(cb, "prod-plain", "Dolo 650")
    invoice_id, line_id, receipt_id = _import(cb, med, ordered=10)

    cb.dispatch(Command(name="receiving.verifyLine", correlation=_corr("v1"), payload={
        "receiptId": receipt_id, "lineId": line_id,
        "batchNo": "ABC-123", "exp": _EXP, "mrp": 3420, "receivedQty": 10,
    }))
    r = cb.dispatch(Command(name="receiving.acceptGoods", correlation=_corr("a1"),
                            payload={"receiptId": receipt_id}))

    assert len(r.result["batches"]) == 1
    line = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data["lines"][0]
    assert line["receivedQty"] == 10
    assert [b["batchNo"] for b in line["batches"]] == ["ABC-123"]


def test_a_short_delivery_is_visible_against_what_was_ordered(container):
    """Splitting must not hide a shortfall: five ordered, three arrived across two
    batches, and the gap stays plain to see."""
    cb, qb = container["command_bus"], container["query_bus"]
    med = _catalogue(cb, "prod-short", "Pan 40")
    invoice_id, line_id, receipt_id = _import(cb, med, ordered=5)

    cb.dispatch(Command(name="receiving.verifyLine", correlation=_corr("v3"), payload={
        "receiptId": receipt_id, "lineId": line_id,
        "batches": [
            {"batchNo": "ABC-123", "exp": _EXP, "mrp": 3420, "receivedQty": 2},
            {"batchNo": "XYZ-456", "exp": _EXP, "mrp": 3420, "receivedQty": 1},
        ],
    }))
    line = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data["lines"][0]
    assert (line["orderedQty"], line["receivedQty"]) == (5, 3)


def test_re_verifying_replaces_the_batches_rather_than_adding_to_them(container):
    """A pharmacist who mis-keys a batch fixes it by restating the line. The
    correction must not leave the earlier reading behind as phantom stock."""
    cb, qb = container["command_bus"], container["query_bus"]
    med = _catalogue(cb, "prod-redo", "Azithral 500")
    invoice_id, line_id, receipt_id = _import(cb, med, ordered=5)

    cb.dispatch(Command(name="receiving.verifyLine", correlation=_corr("v4a"), payload={
        "receiptId": receipt_id, "lineId": line_id,
        "batches": [{"batchNo": "WRONG-1", "exp": _EXP, "mrp": 3420, "receivedQty": 5}],
    }))
    cb.dispatch(Command(name="receiving.verifyLine", correlation=_corr("v4b"), payload={
        "receiptId": receipt_id, "lineId": line_id,
        "batches": [
            {"batchNo": "ABC-123", "exp": _EXP, "mrp": 3420, "receivedQty": 4},
            {"batchNo": "XYZ-456", "exp": _EXP, "mrp": 3420, "receivedQty": 1},
        ],
    }))
    r = cb.dispatch(Command(name="receiving.acceptGoods", correlation=_corr("a4"),
                            payload={"receiptId": receipt_id}))

    lots = [qb.dispatch(Query(name="inventory.getBatch", params={"id": b["batchId"]})).data
            for b in r.result["batches"]]
    assert sorted(l["batchNo"] for l in lots) == ["ABC-123", "XYZ-456"]   # WRONG-1 never reached stock
    line = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data["lines"][0]
    assert line["receivedQty"] == 5


def test_the_same_batch_twice_on_one_line_is_rejected(container):
    """Two entries for one batch is a counting mistake, not a split - and silently
    merging them would hide it."""
    cb = container["command_bus"]
    med = _catalogue(cb, "prod-dup", "Ranitidine 150")
    _, line_id, receipt_id = _import(cb, med, ordered=5)

    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.verifyLine", correlation=_corr("v5"), payload={
            "receiptId": receipt_id, "lineId": line_id,
            "batches": [
                {"batchNo": "ABC-123", "exp": _EXP, "mrp": 3420, "receivedQty": 2},
                {"batchNo": "ABC-123", "exp": _EXP, "mrp": 3420, "receivedQty": 3},
            ],
        }))
    assert e.value.code == ErrorCode.VALIDATION_FAILED


def test_every_batch_on_the_line_must_have_a_usable_expiry(container):
    """The expired-on-arrival gate (INV-4) applies to each batch, not just the
    first - otherwise a split line becomes a way to smuggle one past it."""
    cb = container["command_bus"]
    med = _catalogue(cb, "prod-exp", "Cetzine 10")
    _, line_id, receipt_id = _import(cb, med, ordered=5)

    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.verifyLine", correlation=_corr("v6"), payload={
            "receiptId": receipt_id, "lineId": line_id,
            "batches": [
                {"batchNo": "ABC-123", "exp": _EXP, "mrp": 3420, "receivedQty": 4},
                {"batchNo": "XYZ-456", "exp": "2019-01-31", "mrp": 3420, "receivedQty": 1},
            ],
        }))
    assert e.value.code == ErrorCode.INVALID_EXPIRY
