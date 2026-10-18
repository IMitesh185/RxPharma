from copy import deepcopy

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection
from test_saved_bills import save_bill


def settings(container):
    return container["query_bus"].dispatch(Query(name="printing.getSettings", params={})).data


def save(container, value, correlation):
    return container["command_bus"].dispatch(Command(name="printing.saveSettings", payload=value, correlation=correlation)).result


def test_preprinted_is_default_and_plain_paper_is_opt_in(container):
    current = settings(container)
    assert current["printing"]["defaultMode"] == "preprinted"
    assert not current["printing"]["plainPaperEnabled"]
    assert not current["printing"]["configured"]
    current["pharmacy"]["name"] = "Test Medical"
    saved = save(container, current, "settings-first")
    assert saved == settings(container)
    assert saved["printing"]["configured"]
    current["printing"]["defaultMode"] = "plain"
    current["version"] = saved["version"]
    with pytest.raises(DomainRejection):
        save(container, current, "plain-disabled")
    current["printing"]["plainPaperEnabled"] = True
    assert save(container, current, "plain-enabled")["printing"]["defaultMode"] == "plain"


@pytest.mark.parametrize("fault", ["outside", "overlap", "row", "duplicate", "image"])
def test_bad_layout_is_rejected(container, fault):
    value = settings(container)
    value["pharmacy"]["name"] = "Test Medical"
    layout = value["printing"]["preprinted"]
    if fault == "outside": layout["fields"][0]["x"] = 205
    if fault == "overlap": layout["fields"][0]["y"] = 50
    if fault == "row": layout["table"]["bottom"] = 51
    if fault == "duplicate": layout["fields"].append(deepcopy(layout["fields"][0]))
    if fault == "image": layout["background"] = "https://untrusted.example/image.svg"
    with pytest.raises(DomainRejection):
        save(container, value, "bad-" + fault)


def test_pharmacy_details_are_frozen_at_bill_save(seeded):
    value = settings(seeded)
    value["pharmacy"]["name"] = "Original Medical"
    saved_settings = save(seeded, value, "pharmacy-before")
    sale_id, _ = save_bill(seeded, "pharmacy-bill")
    saved_settings["pharmacy"]["name"] = "Renamed Medical"
    save(seeded, saved_settings, "pharmacy-after")
    bill = seeded["query_bus"].dispatch(Query(name="printing.getBill", params={"saleId": sale_id})).data
    assert bill["pharmacy"]["name"] == "Original Medical"


def test_stale_settings_cannot_overwrite_a_new_version(container):
    value = settings(container)
    value["pharmacy"]["name"] = "Test Medical"
    save(container, value, "first")
    with pytest.raises(DomainRejection):
        save(container, value, "stale")