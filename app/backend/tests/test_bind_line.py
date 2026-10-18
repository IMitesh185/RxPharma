"""Saying which medicine a bill line names.

A distributor prints "AD 100MG CAPULES"; the shop's list says "A to Z Capsules".
Import binds what it recognises and leaves the rest blank rather than guessing,
because stock is always stock OF something. This is where the pharmacist settles
it - and until they do, the goods cannot become stock.
"""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode

_EXP = "2028-04-30"


def _import_unknown(cb, name="AD 100MG CAPULES"):  # noqa: ANN001
    """A bill naming a medicine the shop has never catalogued."""
    r = cb.dispatch(Command(name="receiving.importInvoice", correlation="bind-inv",
                            payload={"distributor": "AMI Enterprises", "invoiceNo": "2A/68334",
                                     "date": "2026-07-25",
                                     "lines": [{"medName": name, "orderedQty": 1, "batchNo": "GC25399A",
                                                "exp": _EXP, "mrp": 12800, "rate": 9752}]}))
    invoice_id, line_id = r.result["invoiceId"], r.result["lineIds"][0]
    rcpt = cb.dispatch(Command(name="receiving.openReceipt", correlation="bind-rcpt",
                               payload={"invoiceId": invoice_id})).result["receiptId"]
    return invoice_id, line_id, rcpt


def _catalogue(cb, med_id="prod-atoz", brand="A to Z"):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation=f"bind-cat-{med_id}",
                        payload={"productId": med_id, "brand": brand, "molecule": "multivitamin",
                                 "strength": "100mg", "form": "capsule", "pack": "15s"}))
    return med_id


def test_an_unrecognised_name_is_left_blank_rather_than_guessed(container):
    """A wrong guess would put the wrong medicine on the shelf. Blank is honest."""
    cb, qb = container["command_bus"], container["query_bus"]
    invoice_id, _, _ = _import_unknown(cb)
    inv = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data
    assert inv["lines"][0]["medId"] == ""


def test_goods_cannot_become_stock_until_the_line_names_a_medicine(container):
    """Stock is always stock OF something - accepting an unbound line would create
    a quantity of nothing."""
    cb = container["command_bus"]
    _, line_id, receipt_id = _import_unknown(cb)
    cb.dispatch(Command(name="receiving.verifyLine", correlation="bind-v1",
                        payload={"receiptId": receipt_id, "lineId": line_id,
                                 "batchNo": "GC25399A", "exp": _EXP, "mrp": 12800, "receivedQty": 1}))
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.acceptGoods", correlation="bind-a1",
                            payload={"receiptId": receipt_id}))
    assert e.value.code == ErrorCode.NOT_FOUND


def test_binding_the_line_lets_the_goods_reach_the_shelf(container):
    """Once the pharmacist says what it is, the same goods go through untouched."""
    cb, qb = container["command_bus"], container["query_bus"]
    invoice_id, line_id, receipt_id = _import_unknown(cb)
    med_id = _catalogue(cb)

    cb.dispatch(Command(name="receiving.bindLine", correlation="bind-b1",
                        payload={"invoiceId": invoice_id, "lineId": line_id, "medId": med_id}))
    cb.dispatch(Command(name="receiving.verifyLine", correlation="bind-v2",
                        payload={"receiptId": receipt_id, "lineId": line_id,
                                 "batchNo": "GC25399A", "exp": _EXP, "mrp": 12800, "receivedQty": 1}))
    r = cb.dispatch(Command(name="receiving.acceptGoods", correlation="bind-a2",
                            payload={"receiptId": receipt_id}))

    assert [b["medId"] for b in r.result["batches"]] == [med_id]
    inv = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data
    assert inv["lines"][0]["medId"] == med_id
    assert inv["lines"][0]["matchedBrand"] == "A to Z 100"


def test_a_line_cannot_be_bound_to_a_medicine_that_does_not_exist(container):
    """Binding to an id nobody catalogued would only move the failure later."""
    cb = container["command_bus"]
    invoice_id, line_id, _ = _import_unknown(cb)
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.bindLine", correlation="bind-b2",
                            payload={"invoiceId": invoice_id, "lineId": line_id, "medId": "ghost"}))
    assert e.value.code == ErrorCode.NOT_FOUND


def test_rebinding_corrects_an_earlier_mistake(container):
    """The pharmacist picked the wrong medicine off the list; the last word wins,
    and the whole history of the correction stays on the record."""
    cb, qb = container["command_bus"], container["query_bus"]
    invoice_id, line_id, _ = _import_unknown(cb)
    wrong = _catalogue(cb, "prod-wrong", "Becosules")
    right = _catalogue(cb, "prod-right", "A to Z")

    cb.dispatch(Command(name="receiving.bindLine", correlation="bind-b3",
                        payload={"invoiceId": invoice_id, "lineId": line_id, "medId": wrong}))
    cb.dispatch(Command(name="receiving.bindLine", correlation="bind-b4",
                        payload={"invoiceId": invoice_id, "lineId": line_id, "medId": right}))

    inv = qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data
    assert inv["lines"][0]["medId"] == right
