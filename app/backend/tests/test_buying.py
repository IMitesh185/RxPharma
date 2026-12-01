"""Buying — the "what to order" ranked list (Ch19/20). A customer order tops the
stack; fast movers and recently-sold-low stock follow. Suggested quantities come
from velocity + pack size. Proves the composed `order.getSuggestions` and its
primitives (custorder, report.salesByProduct, inventory.listProducts)."""
from __future__ import annotations

from rxpharma.contracts.envelopes import Command, Query


def _catalogue(cb, pid, brand, pack="10s", form="tablet"):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", payload={
        "productId": pid, "brand": brand, "molecule": "m", "strength": "10mg",
        "form": form, "pack": pack,
    }, correlation=f"cat-{pid}"))


def _stock(cb, corr, med, qty, rate=1000, exp="2027-06-30", dist="DistCo", pack=10):  # noqa: ANN001
    """Receive → verify → accept → place: leaves `qty` base units (tablets) saleable.

    The invoice counts strips; receiving converts them to tablets with the product's
    tablets-per-strip, so a quantity that is not a whole number of strips is topped up
    with a stock adjustment."""
    strips = -(-qty // pack)
    imp = cb.dispatch(Command(name="receiving.importInvoice", payload={
        "distributor": dist, "invoiceNo": corr.upper(), "date": "2026-07-01",
        "lines": [{"medId": med, "orderedQty": strips, "batchNo": f"{corr}-B",
                   "exp": exp, "mrp": rate * 2, "rate": rate}],
    }, correlation=f"{corr}-imp"))
    inv, line = imp.result["invoiceId"], imp.result["lineIds"][0]
    rid = cb.dispatch(Command(name="receiving.openReceipt", payload={"invoiceId": inv},
                              correlation=f"{corr}-open")).result["receiptId"]
    cb.dispatch(Command(name="receiving.verifyLine", payload={
        "receiptId": rid, "lineId": line, "batchNo": f"{corr}-B", "exp": exp,
        "mrp": rate * 2, "receivedQty": strips,
    }, correlation=f"{corr}-ver"))
    acc = cb.dispatch(Command(name="receiving.acceptGoods", payload={"receiptId": rid},
                              correlation=f"{corr}-acc")).result
    if strips * pack != qty:
        cb.dispatch(Command(name="inventory.adjust", payload={
            "batchId": acc["batches"][0]["batchId"], "delta": qty - strips * pack,
            "reason": "test: not a whole number of strips"}, correlation=f"{corr}-adj"))
    for i, b in enumerate(acc["batches"]):
        cb.dispatch(Command(name="inventory.place", payload={"batchId": b["batchId"], "locationId": f"S-{i}"},
                            correlation=f"{corr}-pl-{i}"))
    return acc["batches"][0]["batchId"]


def _sell(cb, corr, med, qty, method="cash"):  # noqa: ANN001
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation=f"{corr}-s")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": med, "qty": qty},
                        correlation=f"{corr}-a"))
    cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": method},
                        correlation=f"{corr}-x"))


def test_list_products_reports_on_hand(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-a", "Aye 10")
    _stock(cb, "sa", "prod-a", 100)
    prods = {p["productId"]: p for p in qb.dispatch(Query(name="inventory.listProducts", params={})).data}
    assert prods["prod-a"]["onHand"] == 100
    assert prods["prod-a"]["packSize"] == 10 and prods["prod-a"]["brand"] == "Aye 10"


def test_sales_by_product_counts_units(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-a", "Aye 10")
    _stock(cb, "sa", "prod-a", 100)
    _sell(cb, "s1", "prod-a", 8)
    _sell(cb, "s2", "prod-a", 5)
    by = qb.dispatch(Query(name="report.salesByProduct", params={})).data
    assert by["byProduct"]["prod-a"] == 13


def test_customer_order_tops_the_list(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-a", "Aye 10")
    _stock(cb, "sa", "prod-a", 100)
    cb.dispatch(Command(name="custorder.place", payload={
        "customerName": "Mrs Rao", "medId": "prod-a", "medName": "Aye 10",
        "qty": 20, "neededBy": "2026-08-05",
    }, correlation="co1"))
    assert len(qb.dispatch(Query(name="custorder.getOpen", params={})).data) == 1

    sug = qb.dispatch(Query(name="order.getSuggestions", params={})).data
    top = sug["rows"][0]
    assert top["tier"] == 1 and "customer" in top["reasons"] and top["productId"] == "prod-a"
    assert top["customerQty"] == 20 and "Mrs Rao" in top["customerNames"]
    assert top["suggestedQty"] >= 20                      # at least the customer ask
    assert sug["customerCount"] == 1


def test_fast_mover_and_low_stock_appear(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-fast", "Fast 10")
    _stock(cb, "sf", "prod-fast", 500)                    # well stocked
    for i in range(3):
        _sell(cb, f"fs{i}", "prod-fast", 5)               # 15 units this week -> fast
    _catalogue(cb, "prod-low", "Low 10")
    _stock(cb, "sl", "prod-low", 12)                      # onHand 12 <= level -> low

    sug = qb.dispatch(Query(name="order.getSuggestions", params={})).data
    rows = {r["productId"]: r for r in sug["rows"]}
    assert "fast" in rows["prod-fast"]["reasons"] and rows["prod-fast"]["tier"] == 3
    assert rows["prod-fast"]["soldWeek"] == 15             # velocity surfaced for awareness
    assert "low" in rows["prod-low"]["reasons"] and rows["prod-low"]["onHand"] == 12
    assert rows["prod-low"]["suggestedQty"] == 30          # restock the low item to about the level
    assert sug["fastCount"] >= 1 and sug["restockCount"] >= 1


def test_catch_item_is_its_own_tier(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-a", "Aye 10")
    _stock(cb, "sa", "prod-a", 100)                       # well stocked -> only here because it was caught
    cb.dispatch(Command(name="custorder.place", payload={
        "medName": "Aye 10", "medId": "prod-a", "qty": 2, "kind": "catch",
    }, correlation="catch1"))
    sug = qb.dispatch(Query(name="order.getSuggestions", params={})).data
    row = next(r for r in sug["rows"] if r["productId"] == "prod-a")
    assert "catch" in row["reasons"] and "customer" not in row["reasons"] and row["tier"] == 2
    assert sug["catchCount"] == 1

    # a real customer order for the same medicine outranks the catch (tier 1, customer)
    cb.dispatch(Command(name="custorder.place", payload={
        "customerName": "Mrs Rao", "medName": "Aye 10", "medId": "prod-a", "qty": 3,
    }, correlation="cust1"))
    row2 = next(r for r in qb.dispatch(Query(name="order.getSuggestions", params={})).data["rows"] if r["productId"] == "prod-a")
    assert "customer" in row2["reasons"] and row2["tier"] == 1


def test_uncatalogued_customer_order_is_a_standalone_row_and_closes(container):
    cb, qb = container["command_bus"], container["query_bus"]
    oid = cb.dispatch(Command(name="custorder.place", payload={
        "customerName": "Walk-in", "medName": "Some New Med", "qty": 5,
    }, correlation="co1")).result["orderId"]
    sug = qb.dispatch(Query(name="order.getSuggestions", params={})).data
    assert any(r["name"] == "Some New Med" and r["productId"] == "" and r["tier"] == 1 for r in sug["rows"])

    cb.dispatch(Command(name="custorder.close", payload={"orderId": oid, "outcome": "ordered"}, correlation="cc1"))
    assert qb.dispatch(Query(name="custorder.getOpen", params={})).data == []


def test_supply_by_product_and_row_carries_supplier(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-low", "Low 10")
    _stock(cb, "sl", "prod-low", 12, rate=800)            # low + supplied by DistCo, mrp 1600
    supply = qb.dispatch(Query(name="receiving.getSupplyByProduct", params={})).data
    assert supply["prod-low"]["distributor"] == "DistCo"
    assert supply["prod-low"]["rate"] == 800 and supply["prod-low"]["mrp"] == 1600
    row = next(r for r in qb.dispatch(Query(name="order.getSuggestions", params={})).data["rows"] if r["productId"] == "prod-low")
    assert row["distributor"] == "DistCo" and row["purchaseRate"] == 800 and row["mrp"] == 1600


def test_place_order_stores_po_but_not_a_bill(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-a", "Aye 10")
    _stock(cb, "sa", "prod-a", 12, rate=800)              # received bill "SA" for DistCo
    r = cb.dispatch(Command(name="order.placeNow", payload={
        "distributor": "DistCo",
        "lines": [{"medId": "prod-a", "name": "Aye 10", "qty": 30, "purchaseRate": 800, "mrp": 1600}],
    }, correlation="po1")).result
    assert r["poId"]

    incoming = qb.dispatch(Query(name="order.getIncoming", params={})).data
    po = next(p for p in incoming if p["poId"] == r["poId"])
    assert po["status"] == "placed" and po["distributor"] == "DistCo"
    assert po["lines"][0]["medId"] == "prod-a" and po["lines"][0]["qty"] == 30

    # the placed order is NOT a purchase bill — only the received stock ("SA") is
    bills = qb.dispatch(Query(name="receiving.getInvoicesByDistributor", params={"distributor": "DistCo"})).data
    assert {b["invoiceNo"] for b in bills} == {"SA"}


def test_on_order_stops_a_low_item_from_nagging(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-a", "Aye 10")
    _stock(cb, "sa", "prod-a", 12, rate=800)              # low -> appears in the list
    assert any(r["productId"] == "prod-a" for r in qb.dispatch(Query(name="order.getSuggestions", params={})).data["rows"])

    cb.dispatch(Command(name="order.placeNow", payload={
        "distributor": "DistCo", "lines": [{"medId": "prod-a", "name": "Aye 10", "qty": 50}],
    }, correlation="po1"))
    after = qb.dispatch(Query(name="order.getSuggestions", params={})).data["rows"]
    # avail = 12 on hand + 50 on order = 62 > reorder level -> no longer nags
    assert next((r for r in after if r["productId"] == "prod-a"), None) is None


def test_suppliers_compare_ranks_distributors_cheapest_first(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-a", "Aye 10")
    _stock(cb, "sa1", "prod-a", 50, rate=1000, dist="Alpha Dist")     # Rs10/strip
    _stock(cb, "sa2", "prod-a", 50, rate=800, dist="Bravo Dist")      # Rs8/strip, cheaper
    view = qb.dispatch(Query(name="order.getSuppliers", params={"medId": "prod-a"})).data
    assert view["medId"] == "prod-a" and view["packSize"] == 10
    dists = [r["distributor"] for r in view["rows"]]
    assert set(dists) == {"Alpha Dist", "Bravo Dist"}
    assert dists[0] == "Bravo Dist"                                    # cheapest effective cost first
    assert view["rows"][0]["perStripCost"] == 800 and view["rows"][0]["mrp"] == 1600


def test_scheme_attaches_to_a_supplier_in_the_compare(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-a", "Aye 10")
    _stock(cb, "sa", "prod-a", 50, rate=1000, dist="Alpha Dist")
    cb.dispatch(Command(name="scheme.evaluate", payload={
        "distributor": "Alpha Dist", "medId": "prod-a", "buyQty": 10, "freeQty": 1,
        "exp": "2028-01-01", "rate": 1000,
    }, correlation="sch1"))
    row = next(r for r in qb.dispatch(Query(name="order.getSuppliers", params={"medId": "prod-a"})).data["rows"]
               if r["distributor"] == "Alpha Dist")
    assert row["schemeText"] == "10 + 1 free"
    assert row["effectiveCost"] == (10 * 1000) // 11                   # landed cost per strip after free goods


def test_placed_order_persists_with_channel_and_rich_lines(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-a", "Aye 10")
    _stock(cb, "sa", "prod-a", 50, rate=800, dist="Alpha Dist")
    cb.dispatch(Command(name="order.placeNow", payload={
        "distributor": "Alpha Dist", "channel": "whatsapp",
        "lines": [{"medId": "prod-a", "name": "Aye 10", "qty": 30, "packSize": 10, "purchaseRate": 800, "mrp": 1600}],
    }, correlation="po1"))
    placed = qb.dispatch(Query(name="order.getPlaced", params={})).data
    assert len(placed) == 1
    o = placed[0]
    assert o["distributor"] == "Alpha Dist" and o["channel"] == "whatsapp" and o["status"] == "placed"
    assert o["itemCount"] == 1 and o["total"] == 2400
    ln = o["lines"][0]
    assert ln["strips"] == 3 and ln["perStripCost"] == 800 and ln["amount"] == 2400
    assert qb.dispatch(Query(name="order.getSuggestions", params={})).data["sentCount"] == 1

    # a placed order WITHOUT a send channel (the seed's composed POs) is excluded
    poid = cb.dispatch(Command(name="order.compose", payload={
        "distributor": "Alpha Dist", "lines": [{"medId": "prod-a", "qty": 10}],
    }, correlation="c2")).result["poId"]
    cb.dispatch(Command(name="order.place", payload={"poId": poid}, correlation="p2"))
    assert len(qb.dispatch(Query(name="order.getPlaced", params={})).data) == 1


def test_whole_pack_cream_does_not_suggest_30_tubes_and_feedback_persists(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _catalogue(cb, "prod-cream", "Onabet Cream", pack="", form="cream")
    _stock(cb, "sc", "prod-cream", 1, rate=20202, pack=1)
    # 1 tube in hand with 0 sales should not nag to buy 30 tubes
    rows = {r["productId"]: r for r in qb.dispatch(Query(name="order.getSuggestions", params={})).data["rows"]}
    assert "prod-cream" not in rows

    # Even if sold and out of stock, whole-pack reorder suggests 2 tubes (never 30)
    _sell(cb, "sc-sell", "prod-cream", 1)
    rows2 = {r["productId"]: r for r in qb.dispatch(Query(name="order.getSuggestions", params={})).data["rows"]}
    assert rows2["prod-cream"]["suggestedQty"] <= 2

    # Recommendation feedback is recorded
    cb.dispatch(Command(name="order.recordFeedback", payload={
        "medId": "prod-cream", "medName": "Onabet Cream",
        "recommendedQty": 2, "decidedQty": 1, "action": "modified", "reason": "slow item",
    }, correlation="fb1"))
    fb = qb.dispatch(Query(name="order.getRecommendationFeedback", params={})).data
    assert len(fb) == 1 and fb[0]["action"] == "modified" and fb[0]["reason"] == "slow item"


