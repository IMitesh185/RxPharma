from rxpharma.contracts.envelopes import Query


def test_fefo_returns_earliest_expiring_saleable(seeded):
    res = seeded["query_bus"].dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-dolo"})).data
    assert res is not None
    # batch-dolo-a expires 2026-05-31, batch-dolo-b 2027-01-31 -> FEFO picks A (INV-9)
    assert res["batchId"] == "batch-dolo-a"
    assert res["status"] == "saleable"


def test_fefo_none_for_unstocked_product(seeded):
    res = seeded["query_bus"].dispatch(Query(name="inventory.findSaleableBatch", params={"medId": "prod-crocin"})).data
    assert res is None
