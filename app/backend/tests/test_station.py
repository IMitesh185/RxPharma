"""The station channel: what the PC screen is doing, and a paired phone's scans on their
way to it - counted once, kept until the screen has applied them."""
from __future__ import annotations

import json

import pytest

from rxpharma.contracts.envelopes import Query
from rxpharma.kernel import access
from rxpharma.kernel.stations import StationBoard

from test_device_pairing import _FakeLan, _pair, _remote, _start_pairing  # noqa: F401
from test_receiving_scans import _bill, _product, _strip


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


def test_a_result_is_queued_once_and_kept_until_acknowledged():
    board = StationBoard()
    phone = {"deviceId": "d1", "name": "Ramesh's phone"}
    first = board.deliver("main", "counter", "scan-0001", phone, {"verdict": "confident"})
    assert first["seq"] == 1 and first["deviceName"] == "Ramesh's phone"
    assert board.deliver("main", "counter", "scan-0001", phone, {"verdict": "confident"}) is None
    second = board.deliver("main", "counter", "scan-0002", phone, {"verdict": "check"})
    assert [r["scanId"] for r in board.results("main", 0)["results"]] == ["scan-0001", "scan-0002"]
    assert [r["scanId"] for r in board.results("main", first["seq"])["results"]] == ["scan-0002"]
    board.ack("main", first["seq"])
    assert [r["scanId"] for r in board.results("main", 0)["results"]] == ["scan-0002"]
    board.ack("main", second["seq"])
    assert board.results("main", 0)["results"] == []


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


def test_only_a_shop_pc_sets_state_and_collects_scans(shop):
    assert shop.put("/station/main/state", json={"mode": "counter"}, headers=shop.phone).status_code == 403
    assert shop.get("/station/main/results", headers=shop.phone).status_code == 403
    assert shop.post("/station/main/ack", json={"upTo": 1}, headers=shop.phone).status_code == 403
    assert shop.get("/stations", headers=shop.phone).status_code == 403
    assert shop.get("/stations", headers=shop.pc).status_code == 200
    assert shop.put("/station/bad name/state", json={"mode": "idle"}, headers=shop.pc).status_code in (404, 422)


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


def test_a_scan_with_the_screen_idle_is_refused_not_lost(shop):
    r = shop.post("/station/scan", headers=shop.phone, json={"scanId": "scan-0001", "text": "x"})
    assert r.status_code == 409 and r.json()["code"] == "STATION_IDLE"


class _Strips:
    """Stands in for the strip reader: the catalogue and the shelf are not what is tested."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def read_text(self, text, med_id=""):  # noqa: ANN001, ARG002
        self.texts.append(text)
        return {"verdict": "confident", "reason": "", "medId": "dolo", "medName": "Dolo 650", "batchNo": "AB1234",
                "rawText": text, "timings": {"ocrMs": 0, "totalMs": 3}, "candidates": 1, "score": 1.0, "runnerUp": 0.2,
                "expiryAgrees": "yes"}

    def read(self, data, med_id="", max_side=None):  # noqa: ANN001, ARG002
        return {**self.read_text("from the photo"), "rawText": "from the photo"}


def test_a_counter_scan_reaches_the_screen_exactly_once(shop):
    shop.app.state.container["strip_reader"] = strips = _Strips()
    _state(shop, mode="counter", saleId="sale-1")
    body = {"scanId": "scan-0001", "text": "DOLO 650 B.No. AB1234 EXP 04/28"}

    first = shop.post("/station/scan", headers=shop.phone, json=body).json()
    assert first["mode"] == "counter" and first["duplicate"] is False
    assert first["result"]["verdict"] == "confident" and first["result"]["source"] == "phone"

    again = shop.post("/station/scan", headers=shop.phone, json=body).json()      # a retry after a dropped reply
    assert again["duplicate"] is True and again["result"] == first["result"]
    assert len(strips.texts) == 1                                                  # not read twice

    got = shop.get("/station/main/results?after=0", headers=shop.pc).json()
    assert [r["kind"] for r in got["results"]] == ["counter"]                      # not delivered twice
    assert got["results"][0]["payload"]["batchNo"] == "AB1234"
    assert got["results"][0]["deviceName"] == "Ramesh's phone"

    shop.post("/station/main/ack", json={"upTo": got["results"][0]["seq"]}, headers=shop.pc)
    assert shop.get("/station/main/results?after=0", headers=shop.pc).json()["results"] == []


def test_a_counter_scan_can_send_a_photo_for_the_pc_to_read(shop):
    import base64
    shop.app.state.container["strip_reader"] = _Strips()
    _state(shop, mode="counter")
    photo = base64.b64encode(b"\xff\xd8jpeg").decode()
    r = shop.post("/station/scan", headers=shop.phone, json={"scanId": "scan-0002", "photo": photo}).json()
    assert r["result"]["source"] == "pc" and r["result"]["rawText"] == "from the photo"
    bad = shop.post("/station/scan", headers=shop.phone, json={"scanId": "scan-0003", "photo": "bm90IGEganBlZw=="})
    assert bad.status_code == 400
    nothing = shop.post("/station/scan", headers=shop.phone, json={"scanId": "scan-0004"})
    assert nothing.status_code == 422


def test_a_receiving_scan_is_recorded_on_the_screens_bill(shop):
    container = shop.app.state.container
    cb = container["command_bus"]
    _product(cb, "prod-dolo", "Dolo 650", "650mg")
    _product(cb, "prod-azi", "Azithral 500", "500mg")
    rid, (dolo, _) = _bill(cb)
    _state(shop, mode="receiving", receiptId=rid)

    r = shop.post("/station/scan", headers=shop.phone, json={"scanId": "scan-0005", "text": _strip()}).json()
    assert r["mode"] == "receiving" and r["receiptId"] == rid
    assert r["proposal"]["verdict"] == "match" and r["proposal"]["lineId"] == dolo and r["status"] == "proposed"

    queue = shop.get("/station/main/results", headers=shop.pc).json()["results"]
    assert [(x["kind"], x["scanId"]) for x in queue] == [("receiving", "scan-0005")]
    assert queue[0]["payload"]["proposal"]["lineId"] == dolo

    shop.post("/station/scan", headers=shop.phone, json={"scanId": "scan-0005", "text": _strip()})      # resend
    assert len(shop.get("/station/main/results", headers=shop.pc).json()["results"]) == 1
    # recorded once in the bill's log: the screen's own view of the bill shows one scan
    receipt = container["query_bus"].dispatch(Query(name="receiving.getReceipt", params={"id": rid})).data
    assert [s["scanId"] for s in receipt["scans"]] == ["scan-0005"]


def test_a_phone_is_told_when_the_screen_changes_and_when_a_scan_lands(shop):
    _state(shop, mode="counter")
    shop.app.state.container["strip_reader"] = _Strips()
    seq = shop.app.state.container["changes"].latest
    shop.post("/station/scan", headers=shop.phone, json={"scanId": "scan-0006", "text": "x"})
    sub = shop.get(f"/events?topics=station:main&after={seq}&once=1&wait=1", headers=shop.pc)
    assert "ScanResult" in sub.text


def test_a_stale_screen_is_idle_for_the_phone(shop, monkeypatch):
    _state(shop, mode="counter")
    board = shop.app.state.container["stations"]
    board._clock = lambda: 10_000_000.0          # a very long time later
    assert shop.get("/station/current", headers=shop.phone).json()["mode"] == "idle"
