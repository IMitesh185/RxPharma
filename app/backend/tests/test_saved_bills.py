from rxpharma.contracts.envelopes import Command, Query


def save_bill(container, correlation, quantity=1):
    commands = container["command_bus"]
    sale_id = commands.dispatch(Command(name="sale.start", payload={"label": "Test customer"}, correlation=correlation + "-start")).result["saleId"]
    commands.dispatch(Command(name="sale.addLine", payload={
        "saleId": sale_id, "medId": "prod-dolo", "qty": quantity, "unit": "strip",
    }, correlation=correlation + "-line"))
    result = commands.dispatch(Command(name="sale.settle", payload={"saleId": sale_id, "method": "paid"}, correlation=correlation + "-save"))
    return sale_id, result


def test_saved_bill_has_permanent_number_and_frozen_customer_copy(seeded):
    sale_id, saved = save_bill(seeded, "numbered")
    assert saved.result["billNo"]
    document = seeded["query_bus"].dispatch(Query(name="printing.getBill", params={"saleId": sale_id})).data
    assert document["billNo"] == saved.result["billNo"]
    assert document["customerName"] == "Test customer"
    assert document["lines"][0]["name"] == "Dolo 650"
    assert document["lines"][0]["batch"] == "DL650-2405"
    assert document["total"] == 3050
    assert "purchaseRate" not in document["lines"][0]
    assert "effectivePurchaseCost" not in document["lines"][0]
    replay = seeded["command_bus"].dispatch(Command(name="sale.settle", payload={"saleId": sale_id, "method": "paid"}, correlation="numbered-save"))
    assert replay.replayed
    assert replay.result["billNo"] == document["billNo"]
    stock = seeded["query_bus"].dispatch(Query(name="inventory.getBatch", params={"id": "batch-dolo-a"})).data
    assert stock["qty"] == 90


def test_saved_bills_receive_distinct_searchable_numbers(seeded):
    first_id, first = save_bill(seeded, "first-number")
    second_id, second = save_bill(seeded, "second-number")
    assert first.result["billNo"] != second.result["billNo"]
    found = seeded["query_bus"].dispatch(Query(name="printing.listBills", params={"search": first.result["billNo"]})).data
    assert [bill["saleId"] for bill in found] == [first_id]
    assert second_id != first_id