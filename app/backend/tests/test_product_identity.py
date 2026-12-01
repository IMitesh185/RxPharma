"""Product identity is canonical (Module 02). The same medicine written two ways
-- "Crocin 650" and "Crocin 650mg" -- is ONE product: deduped at catalogue and
bound at the purchase line, so Purchase can never fork a duplicate medId (the
pharmacist's "it is one and the same" rule). No AI: deterministic normalisation.
"""
from __future__ import annotations

from sqlalchemy import func, select

from rxpharma.contexts.inventory.identity import (
    brand_root, canonical_key, display_name, pack_known, pack_size, parse_pack, score_match, strips_per_box,
)
from rxpharma.contexts.inventory.projectors import ProductRow
from rxpharma.contracts.envelopes import Command, Query


# ---- pure normalisation ----------------------------------------------------

def test_canonical_key_collapses_unit_spelling():
    a = canonical_key("Crocin 650", "650mg", "tablet")
    b = canonical_key("Crocin 650mg", "650mg", "tablet")
    c = canonical_key("CROCIN 650 MG tablet", "", "tablet")
    assert a == b == c == "crocin|650mg|tablet"


def test_canonical_key_keeps_real_differences():
    base = canonical_key("Crocin 650", "650mg", "tablet")
    assert canonical_key("Crocin 500", "500mg", "tablet") != base    # strength
    assert canonical_key("Dolo 650", "650mg", "tablet") != base      # brand
    assert canonical_key("Crocin 650", "650mg", "syrup") != base     # form


def test_brand_root_strips_strength_and_form():
    assert brand_root("Crocin 650mg tablet") == "crocin"
    assert brand_root("Dolo 650") == "dolo"


def test_display_name_is_consistent_and_safe():
    # every product reads the same way: brand + dose NUMBER, unit dropped
    assert display_name("Crocin 650", "650mg") == "Crocin 650"
    assert display_name("Crocin 50mg", "50mg") == "Crocin 50"
    assert display_name("Alprax 0.5", "0.5mg") == "Alprax 0.5"
    # a number/salt that is NOT the dose is preserved (Vitamin B12, "Mg" magnesium)
    assert display_name("Vitamin B12", "1500mcg") == "Vitamin B12 1500"


def test_pack_size_derivation():
    # tablets/capsules take their strip count; everything else is sold whole (1)
    assert pack_size("tablet", "30s") == 30
    assert pack_size("tablet", "10s") == 10
    assert pack_size("capsule", "15's") == 15
    assert pack_size("tablet", "") == 10           # sensible default
    assert pack_size("syrup", "100ml") == 1        # not loose -> whole
    assert pack_size("injection", "1s") == 1


def test_a_box_of_strips_is_never_read_as_a_strip_of_that_many():
    # "2x10" is 2 strips of 10 tablets, not a strip of 2
    for text, tabs, strips in [("2x10", 10, 2), ("1x10", 10, 1), ("1x15", 15, 1), ("10x10", 10, 10),
                               ("3 x 10", 10, 3), ("2\u00d710", 10, 2), ("box of 2 strips x 10 tabs", 10, 2),
                               ("10s", 10, 0), ("15's", 15, 0), ("10 tabs", 10, 0), ("strip of 14", 14, 0),
                               ("30", 30, 0), ("10 tablets, 3 strips", 10, 3)]:
        assert parse_pack("tablet", text) == (tabs, strips), text
        assert pack_size("tablet", text) == tabs, text
        assert strips_per_box("tablet", text) == strips, text


def test_an_unstated_strip_size_is_assumed_but_flagged():
    assert parse_pack("tablet", "") == (0, 0) and not pack_known("tablet", "")
    assert parse_pack("tablet", "box of 2 strips") == (0, 2) and not pack_known("tablet", "box of 2 strips")
    assert pack_size("tablet", "box of 2 strips") == 10        # assumed, never 2
    assert pack_known("tablet", "2x10") and pack_known("tablet", "30s")
    assert pack_known("syrup", "") and parse_pack("syrup", "100ml") == (1, 0)


def test_score_match_tiers():
    assert score_match("Crocin 650mg", "Crocin 650", "paracetamol", "650mg")[0] == 1.0
    assert score_match("Crocin 500", "Crocin 650", "paracetamol", "650mg")[0] < 0.9    # diff strength
    assert score_match("Dolo 650", "Crocin 650", "paracetamol", "650mg")[0] == 0.0     # diff brand
    assert score_match("Paracetamol 650", "Crocin 650", "paracetamol", "650mg")[0] == 0.8  # salt


# ---- catalogue dedup by identity -------------------------------------------

def _catalogue(cb, brand, strength="650mg", form="tablet", mol="paracetamol", pid=None):  # noqa: ANN001
    return cb.dispatch(Command(
        name="inventory.catalogueProduct",
        payload={"productId": pid, "brand": brand, "molecule": mol, "strength": strength, "form": form},
        correlation=f"cat-{brand}-{strength}",
    )).result


def _count_products(container) -> int:  # noqa: ANN001
    with container["db"].session() as s:
        return s.execute(select(func.count()).select_from(ProductRow)).scalar()


def test_catalogue_reuses_existing_identity(container):
    cb = container["command_bus"]
    first = _catalogue(cb, "Crocin 650", pid="prod-crocin")["productId"]
    again = _catalogue(cb, "Crocin 650mg")["productId"]          # same medicine, other spelling
    assert again == first == "prod-crocin"
    assert _count_products(container) == 1                        # not two


def test_catalogue_keeps_genuinely_different_products(container):
    cb = container["command_bus"]
    a = _catalogue(cb, "Crocin 650")["productId"]
    b = _catalogue(cb, "Crocin 500", strength="500mg")["productId"]
    assert a != b
    assert _count_products(container) == 2


# ---- the purchase line is corrected at the source --------------------------

def test_import_binds_bill_name_to_existing_product(container):
    cb, qb = container["command_bus"], container["query_bus"]
    pid = _catalogue(cb, "Crocin 650", pid="prod-crocin")["productId"]
    imported = cb.dispatch(Command(
        name="receiving.importInvoice",
        payload={"distributor": "MediSupply", "invoiceNo": "T-1", "date": "2026-07-01", "lines": [
            # the bill names it "Crocin 650mg" and carries NO medId
            {"medName": "Crocin 650mg", "orderedQty": 10, "batchNo": "B1",
             "exp": "2027-01-31", "mrp": 3200, "rate": 2000},
        ]},
        correlation="imp-1",
    )).result
    inv = qb.dispatch(Query(name="receiving.getInvoice", params={"id": imported["invoiceId"]})).data
    line = inv["lines"][0]
    assert line["medId"] == pid                  # bound to the existing product, not a new SKU
    assert line["matchedBrand"] == "Crocin 650"  # normalised, consistent, shown (never silent)


def test_resolve_is_honest_when_unknown(container):
    _catalogue(container["command_bus"], "Crocin 650", pid="prod-crocin")
    res = container["query_bus"].dispatch(
        Query(name="inventory.resolveProduct", params={"name": "Zoodle 999"})
    ).data
    assert res["best"] is None                   # no false match


def test_size_variant_asks_pharmacist_while_unit_spelling_auto_binds(container):
    cb, qb = container["command_bus"], container["query_bus"]
    dolo_id = _catalogue(cb, "Dolo 650", strength="650mg", form="tablet", mol="paracetamol", pid="prod-dolo")["productId"]
    onabet_id = _catalogue(cb, "Onabet Cream 10Mg", strength="10mg", form="cream", mol="sertaconazole", pid="prod-onabet")["productId"]
    imported = cb.dispatch(Command(
        name="receiving.importInvoice",
        payload={"distributor": "AMI Enterprises", "invoiceNo": "A-101", "date": "2026-07-25", "lines": [
            {"medName": "Dolo 650 Mg", "orderedQty": 5, "batchNo": "DL1", "exp": "2028-04-30", "mrp": 3050, "rate": 2100},
            {"medName": "ONABET CREAM SMALL", "orderedQty": 2, "batchNo": "OB1", "exp": "2028-03-31", "mrp": 26515, "rate": 20202,
             "hsn": "30049099", "gstRateBps": 1200, "mfr": "Glenmark"},
        ]},
        correlation="imp-size-1",
    )).result
    inv = qb.dispatch(Query(name="receiving.getInvoice", params={"id": imported["invoiceId"]})).data
    # Exact brand + strength auto-binds
    assert inv["lines"][0]["medId"] == dolo_id
    # Implied size ("SMALL" vs "10Mg") stays unbound for explicit confirmation, and resolves as a candidate
    assert inv["lines"][1]["medId"] == ""
    cand = qb.dispatch(Query(name="inventory.resolveProduct", params={"name": "ONABET CREAM SMALL", "threshold": 0.95})).data
    assert cand["best"] is None
    assert cand["candidates"][0]["productId"] == onabet_id
    # Confirming once binds, enriches master fields (HSN/GST/Mfr), and remembers the alias
    cb.dispatch(Command(
        name="receiving.bindLine",
        payload={"invoiceId": imported["invoiceId"], "lineId": inv["lines"][1]["lineId"], "medId": onabet_id},
        correlation="bind-onabet",
    ))
    prod = qb.dispatch(Query(name="inventory.getProduct", params={"id": onabet_id})).data
    assert prod["hsn"] == "30049099"
    assert prod["gstRateBps"] == 1200
    assert prod["mfr"] == "Glenmark"
    assert qb.dispatch(Query(name="ledger.resolveName", params={"name": "ONABET CREAM SMALL"})).data["productId"] == onabet_id

