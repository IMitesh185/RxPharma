"""The catalogue grows from bills and orders (task 10.3): names the pharmacist confirms, spellings that are remembered."""
from __future__ import annotations

import pytest

from rxpharma.contexts.ledger.catalogue import draft_from_name, name_key
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection

EXP = "2028-04-30"
DYTOR = "prod-dytor"


@pytest.fixture
def shop(container):
    cb, qb = container["command_bus"], container["query_bus"]
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation="cn-cat", payload={
        "productId": DYTOR, "brand": "Dytor", "molecule": "torsemide", "strength": "10mg", "form": "tablet", "pack": "15s"}))
    return cb, qb


def _bill(cb, tag, name, distributor="Kamal Medico", code="", accept_open=True):  # noqa: ANN001
    imp = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"cn-{tag}-imp", payload={
        "distributor": distributor, "invoiceNo": f"CN-{tag}", "date": "2026-10-12",
        "lines": [{"medName": name, "orderedQty": 2, "batchNo": f"B-{tag}", "exp": EXP, "mrp": 11651, "rate": 8877,
                   "taxable": 17000, "productCode": code, "mfr": "Acme Labs"}]}))
    return imp.result["invoiceId"], imp.result["lineIds"][0]


def _line(qb, invoice_id):  # noqa: ANN001
    return qb.dispatch(Query(name="receiving.getInvoice", params={"id": invoice_id})).data["lines"][0]


def _names(qb):  # noqa: ANN001
    return qb.dispatch(Query(name="ledger.getUnmatchedNames", params={})).data


def _confirm(cb, tag, **payload):  # noqa: ANN001
    """What the screen does: settle the name, and for a new medicine bind what was waiting straight after."""
    done = cb.dispatch(Command(name="catalogue.confirmName", correlation=f"cn-conf-{tag}", payload=payload)).result
    if done.get("bindWaiting"):
        done = {**done, **cb.dispatch(Command(name="catalogue.bindWaiting", correlation=f"cn-bind-{tag}", payload={"name": payload["name"]})).result}
    return done


def test_spellings_are_compared_on_letters_and_digits():
    assert name_key("Crocin 650 Tab.") == name_key("CROCIN-650 tab") == "crocin650tab"


def test_a_draft_product_is_read_from_the_name_and_is_only_a_draft():
    d = draft_from_name("ZZ NEW BRAND 5 TAB 10's")
    assert (d["brand"], d["strength"], d["form"], d["pack"]) == ("Zz New Brand", "5mg", "tablet", "10's")
    assert draft_from_name("COUGHEX SYP 100ML")["form"] == "syrup"
    assert draft_from_name("MYSTERY STUFF")["form"] == ""                  # not guessed when the name does not say


def test_a_name_on_a_bill_is_listed_with_a_draft_and_the_products_it_looks_like(shop):
    cb, qb = shop
    _bill(cb, "a", "DYTR 10 TAB", code="4369")
    [row] = _names(qb)
    assert (row["name"], row["sources"], row["bills"], row["productCode"], row["mfr"]) == ("DYTR 10 TAB", ["bill"], 1, "4369", "Acme Labs")
    assert row["draft"]["form"] == "tablet" and row["draft"]["strength"] == "10mg"
    assert [s["productId"] for s in row["suggestions"]] == [DYTOR]            # close to Dytor: offered, never taken


def test_the_same_name_from_two_distributors_is_one_name_to_confirm(shop):
    cb, qb = shop
    _bill(cb, "a", "ZZ NEW BRAND 5 TAB", distributor="Kamal Medico")
    _bill(cb, "b", "ZZ-NEW BRAND 5 tab.", distributor="Mahavir Agencies")
    [row] = _names(qb)
    assert row["bills"] == 2 and sorted(row["distributors"]) == ["Kamal Medico", "Mahavir Agencies"]


def test_confirming_a_new_medicine_adds_it_binds_the_waiting_line_and_stops_listing_the_name(shop):
    cb, qb = shop
    invoice, _ = _bill(cb, "n", "ZZ NEW BRAND 5 TAB")
    assert _line(qb, invoice)["medId"] == ""
    done = _confirm(cb, "n", name="ZZ NEW BRAND 5 TAB", action="new", brand="Zz New Brand", molecule="newmol", strength="5mg", form="tablet", pack="10s")
    assert done["billLines"] == 1 and done["productId"]
    assert _line(qb, invoice)["medId"] == done["productId"]                   # the bill line now names the new medicine
    assert qb.dispatch(Query(name="inventory.getProduct", params={"id": done["productId"]})).data["strength"] == "5mg"
    assert _names(qb) == []


def test_a_confirmed_spelling_is_recognised_on_the_next_bill_by_itself(shop):
    cb, qb = shop
    _bill(cb, "s1", "DYTR 10 TAB", code="4369")
    done = _confirm(cb, "s", name="DYTR 10 TAB", action="same", productId=DYTOR)
    assert done["productId"] == DYTOR and done["billLines"] == 1
    later, _ = _bill(cb, "s2", "dytr-10 tab.", distributor="Someone Else")
    assert _line(qb, later)["medId"] == DYTOR                                  # a spelling nothing else would have matched
    variants = qb.dispatch(Query(name="ledger.getNameVariants", params={"productId": DYTOR})).data
    assert [v["name"] for v in variants] == ["DYTR 10 TAB"]


def test_an_ignored_name_stops_being_listed_and_binds_to_nothing(shop):
    cb, qb = shop
    invoice, _ = _bill(cb, "i", "FREIGHT CHARGES")
    done = _confirm(cb, "i", name="FREIGHT CHARGES", action="ignore")
    assert done["productId"] == "" and done["billLines"] == 0
    assert _names(qb) == [] and _line(qb, invoice)["medId"] == ""
    again, _ = _bill(cb, "i2", "freight charges")
    assert _line(qb, again)["medId"] == "" and _names(qb) == []


def test_lines_on_bills_already_accepted_are_left_alone(shop):
    cb, qb = shop
    invoice, line = _bill(cb, "acc", "ZZ OLD BRAND 5 TAB")
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation="cn-acc-open", payload={"invoiceId": invoice})).result["receiptId"]
    cb.dispatch(Command(name="receiving.bindLine", correlation="cn-acc-bind", payload={"invoiceId": invoice, "lineId": line, "medId": DYTOR}))
    cb.dispatch(Command(name="receiving.verifyLine", correlation="cn-acc-ver", payload={"receiptId": rid, "lineId": line, "batchNo": "B-acc", "exp": EXP, "mrp": 11651, "receivedQty": 2}))
    cb.dispatch(Command(name="receiving.acceptGoods", correlation="cn-acc-acc", payload={"receiptId": rid}))
    assert _confirm(cb, "acc", name="ZZ OLD BRAND 5 TAB", action="same", productId=DYTOR)["billLines"] == 0


def test_a_customers_order_by_name_is_listed_and_follows_the_confirmed_product(shop):
    cb, qb = shop
    oid = cb.dispatch(Command(name="custorder.place", correlation="cn-ord", payload={
        "customerName": "Mrs Rao", "medName": "ZZ NEW BRAND 5 TAB", "qty": 10})).result["orderId"]
    [row] = _names(qb)
    assert (row["sources"], row["orders"], row["bills"]) == (["order"], 1, 0)
    done = _confirm(cb, "ord", name="ZZ NEW BRAND 5 TAB", action="new", brand="Zz New Brand", strength="5mg", form="tablet", pack="10s")
    assert done["orders"] == 1
    [order] = qb.dispatch(Query(name="custorder.getOpen", params={})).data
    assert order["orderId"] == oid and order["medId"] == done["productId"]
    rows = qb.dispatch(Query(name="order.getSuggestions", params={})).data["rows"]
    assert any(r["productId"] == done["productId"] and "customer" in r["reasons"] for r in rows)    # now on the to-order list under its product


def test_a_confirmed_spelling_also_resolves_a_later_customer_order(shop):
    cb, qb = shop
    _confirm(cb, "pre", name="DYTR TEN", action="same", productId=DYTOR)
    cb.dispatch(Command(name="custorder.place", correlation="cn-ord2", payload={"customerName": "Mr Shah", "medName": "dytr  ten", "qty": 15}))
    assert qb.dispatch(Query(name="custorder.getOpen", params={})).data[0]["medId"] == DYTOR


def test_a_new_medicine_must_be_filled_in_and_a_same_must_name_a_real_product(shop):
    cb, qb = shop
    _bill(cb, "v", "ZZ NEW BRAND 5 TAB")
    with pytest.raises(DomainRejection, match="fill in"):
        _confirm(cb, "v1", name="ZZ NEW BRAND 5 TAB", action="new", brand="Zz New Brand", strength="", form="")
    with pytest.raises(DomainRejection):
        _confirm(cb, "v2", name="ZZ NEW BRAND 5 TAB", action="same", productId="prod-nope")
    with pytest.raises(DomainRejection):
        _confirm(cb, "v3", name="  ", action="ignore")
    assert len(_names(qb)) == 1                                                # none of the refusals changed anything


def test_adding_a_medicine_that_is_already_there_reuses_it_rather_than_forking_it(shop):
    cb, qb = shop
    _bill(cb, "r", "DYTOR TEN MG TABLET")
    done = _confirm(cb, "r", name="DYTOR TEN MG TABLET", action="new", brand="Dytor", molecule="torsemide", strength="10mg", form="tablet", pack="15s")
    assert done["productId"] == DYTOR                                          # the one canonical product, as everywhere else


def test_confirmed_names_survive_a_rebuild_of_the_read_model(shop, container):
    cb, qb = shop
    _confirm(cb, "rb", name="DYTR 10 TAB", action="same", productId=DYTOR)
    projector = next(p for p in container["projections"].projectors if p.name == "ldg_name_aliases")
    with container["db"].begin() as s:
        container["projections"].rebuild(s, projector)
    assert qb.dispatch(Query(name="ledger.resolveName", params={"name": "dytr 10 tab"})).data == {"productId": DYTOR, "action": "same"}
