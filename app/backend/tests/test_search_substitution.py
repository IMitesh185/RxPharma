"""O-6: an un-stocked brand proposes a same-salt in-stock equivalent (never auto-swaps)."""
from rxpharma.contracts.envelopes import Command, Query


def test_crocin_proposes_dolo_not_calpol(seeded):
    res = seeded["query_bus"].dispatch(Query(name="search.resolve", params={"q": "crocin"})).data
    assert any(m["brand"].lower().startswith("crocin") for m in res["exact"])
    assert res["substitute"] is not None
    brands = [c["brand"] for c in res["substitute"]["candidates"]]
    assert any("Dolo" in b for b in brands)         # same molecule/strength/form AND in stock
    assert all("Calpol" not in b for b in brands)   # same molecule but NOT in stock -> not proposed
    assert all(c["inStock"] for c in res["substitute"]["candidates"])


def test_in_stock_brand_needs_no_substitute(seeded):
    res = seeded["query_bus"].dispatch(Query(name="search.resolve", params={"q": "dolo"})).data
    assert res["substitute"] is None


def test_propose_substitute_is_proposal_only(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="sub-start")).result["saleId"]
    r = cb.dispatch(Command(name="sale.proposeSubstitute", payload={"saleId": sid, "brandQuery": "crocin"}, correlation="sub-prop"))
    assert r.result["substitute"] is not None
    # proposal only: no line was added to the sale
    view = qb.dispatch(Query(name="sale.getSale", params={"id": sid})).data
    assert view["lines"] == []
