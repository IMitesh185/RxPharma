"""The station channel: what the PC screen is doing, so a paired phone knows which bill a
prescription photo belongs to."""
from __future__ import annotations

import json

import pytest

from rxpharma.kernel.stations import StationBoard

from test_device_pairing import _FakeLan, _pair, _remote, _start_pairing  # noqa: F401


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# -- the board on its own ----------------------------------------------------------------

def test_a_screen_not_heard_from_reads_as_idle():
    clock = _Clock()
    board = StationBoard(clock=clock)
    assert board.state("main")["mode"] == "idle" and not board.state("main")["active"]
    assert board.set_state("main", "counter", "Counter 1", sale_id="sale-1")
    assert board.state("main")["active"] and board.state("main")["saleId"] == "sale-1"
    assert not board.set_state("main", "counter", "Counter 1", sale_id="sale-1")      # a heartbeat changes nothing
    clock.now += 91
    assert board.state("main")["mode"] == "idle" and board.state("main")["saleId"] == ""


def test_a_phone_counts_as_connected_for_a_couple_of_minutes():
    clock = _Clock()
    board = StationBoard(clock=clock)
    assert board.note_phone("main", "d1") and not board.note_phone("main", "d1")
    assert board.state("main")["phones"] == 1
    clock.now += 121
    assert board.state("main")["phones"] == 0


def test_a_mode_must_be_one_of_the_three():
    with pytest.raises(ValueError):
        StationBoard().set_state("main", "dancing", "")


# -- over HTTP ---------------------------------------------------------------------------

@pytest.fixture
def shop(client, monkeypatch):
    """A shop PC (station-scope device) and a paired phone, both talking over HTTPS."""
    client.app.state.lan = _FakeLan()
    codes = {kind: _start_pairing(client, kind)["code"] for kind in ("pc", "phone")}
    remote = _remote(client, monkeypatch)
    pc = _pair(remote, codes["pc"], name="Counter PC", owner="").json()
    phone = _pair(remote, codes["phone"]).json()
    remote.pc = {"Authorization": f"Device {pc['key']}"}
    remote.phone = {"Authorization": f"Device {phone['key']}"}
    remote.phone_id = phone["deviceId"]
    return remote


def _state(shop, **body):
    return shop.put("/station/main/state", json=body, headers=shop.pc)


def test_a_phone_learns_what_the_screen_is_doing(shop):
    assert shop.get("/station/current", headers=shop.phone).json()["mode"] == "idle"
    assert _state(shop, mode="counter", name="Counter 1", saleId="sale-1").status_code == 200
    got = shop.get("/station/current", headers=shop.phone).json()
    assert (got["mode"], got["saleId"], got["active"], got["phones"]) == ("counter", "sale-1", True, 1)


def test_only_a_shop_pc_sets_state(shop):
    assert shop.put("/station/main/state", json={"mode": "counter"}, headers=shop.phone).status_code == 403
    assert shop.get("/stations", headers=shop.phone).status_code == 403
    assert shop.get("/stations", headers=shop.pc).status_code == 200
    assert shop.put("/station/bad name/state", json={"mode": "idle"}, headers=shop.pc).status_code in (404, 422)


def test_a_phone_cannot_use_the_old_scanning_routes(shop):
    assert shop.post("/station/scan", headers=shop.phone, json={"scanId": "scan-0001", "text": "x"}).status_code in (403, 404, 405)
    assert shop.post("/receiving/scans", headers=shop.phone, json={}).status_code in (403, 404, 405)
    assert shop.post("/command", headers=shop.phone, json={"name": "receiving.acceptGoods", "payload": {}}).status_code == 403


def test_the_phone_is_tied_to_the_station_it_was_paired_for(client, monkeypatch):
    client.app.state.lan = _FakeLan()
    code = client.post("/devices/pairing", json={"kind": "phone", "station": "counter-2"}).json()
    assert json.loads(code["qr"])["station"] == "counter-2"
    remote = _remote(client, monkeypatch)
    paired = _pair(remote, code["code"]).json()
    assert paired["station"] == "counter-2"
    headers = {"Authorization": f"Device {paired['key']}"}
    assert remote.get("/station/current", headers=headers).json()["station"] == "counter-2"
    # a phone cannot follow another station's notices
    assert remote.get("/events?topics=station:main&once=1&wait=1", headers=headers).status_code == 403
    assert remote.get("/events?topics=station:counter-2&once=1&wait=1", headers=headers).status_code == 200


def test_a_phone_is_told_when_the_screen_changes(shop):
    seq = shop.app.state.container["changes"].latest
    _state(shop, mode="counter", saleId="sale-9")
    sub = shop.get(f"/events?topics=station:main&after={seq}&once=1&wait=1", headers=shop.pc)
    assert "StateChanged" in sub.text


def test_a_stale_screen_is_idle_for_the_phone(shop, monkeypatch):
    _state(shop, mode="counter")
    board = shop.app.state.container["stations"]
    board._clock = lambda: 10_000_000.0          # a very long time later
    assert shop.get("/station/current", headers=shop.phone).json()["mode"] == "idle"
