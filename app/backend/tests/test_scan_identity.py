from __future__ import annotations

import pytest

from rxpharma.contexts.inventory.identity import scan_identity_matches
from rxpharma.contracts.envelopes import Command, Query


@pytest.mark.parametrize("printed,expected", [
    ("Dolo 650", True), ("DOLO 650mg tablet", True),
    ("Dolo", False), ("Dolo 500", False), ("Dolo 650 mcg", False),
    ("Dolo 650 syrup", False), ("Dolo 650+500", False), ("Paracetamol 650", False),
])
def test_scan_identity_requires_the_brand_and_complete_strength(printed, expected):
    assert scan_identity_matches(printed, "Dolo 650", "650mg", "tablet") is expected


def add_product(container, product_id, brand, strength="650mg", form="tablet"):
    container["command_bus"].dispatch(Command(
        name="inventory.catalogueProduct", correlation="catalogue-" + product_id,
        payload={"productId": product_id, "brand": brand, "strength": strength,
                 "molecule": "paracetamol", "form": form, "pack": "10s"},
    ))


def identify(container, lines):
    return container["query_bus"].dispatch(Query(name="inventory.identifyFromText", params={"lines": lines})).data


def test_brand_alone_and_wrong_strength_are_not_confident(container):
    add_product(container, "dolo", "Dolo 650")
    assert identify(container, ["Dolo 650"])["confident"]
    assert not identify(container, ["Dolo"])["confident"]
    assert not identify(container, ["Dolo 500"])["confident"]
    assert not identify(container, ["Dolo 650 syrup"])["confident"]


def test_conflicting_product_lines_are_not_confident(container):
    add_product(container, "dolo", "Dolo 650")
    add_product(container, "crocin", "Crocin 650")
    result = identify(container, ["Dolo 650", "Crocin 650"])
    assert not result["confident"]
    assert result["runnerUp"] == 1.0


def test_same_brand_and_strength_in_two_forms_is_ambiguous(container):
    add_product(container, "dolo-tablet", "Dolo 650")
    add_product(container, "dolo-syrup", "Dolo 650", form="syrup")
    assert not identify(container, ["Dolo 650"])["confident"]