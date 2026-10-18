"""A photo of the prescription, kept with the bill (D5): stored as a photo only."""
from __future__ import annotations

import base64

import pytest

from rxpharma.contexts.inventory.seed import seed_demo
from rxpharma.contracts.envelopes import Command, Query
from rxpharma.kernel import access

_JPEG = b"\xff\xd8\xff\xe0" + b"7" * 200


@pytest.fixture
def shop(client, monkeypatch):
    container = client.app.state.container
    seed_demo(container)
    phone = container["devices"].pair("dev-phone-9", "phone", "Ramesh's phone", "Ramesh")
    pc = container["devices"].pair("dev-pc-9", "pc", "Counter PC", "")
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1"})
    client.base_url = "https://testserver"
    return client, container, {"Authorization": f"Device {phone}"}, {"Authorization": f"Device {pc}"}


def _settled_sale(container, tag):  # noqa: ANN001
    cb = container["command_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation=f"rx-{tag}-s")).result["saleId"]
    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 10}, correlation=f"rx-{tag}-a"))
    return sid, cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation=f"rx-{tag}-x")).result["billNo"]


def _upload(client, headers, **fields):  # noqa: ANN001
    body = {"prescriptionId": "rx-photo-0001", "photo": base64.b64encode(_JPEG).decode(), **fields}
    return client.post("/prescriptions", headers=headers, json=body)


def test_a_phone_attaches_a_prescription_to_the_open_bill_and_the_bill_number_follows(shop):
    client, container, phone, pc = shop
    cb, qb = container["command_bus"], container["query_bus"]
    sid = cb.dispatch(Command(name="sale.start", payload={}, correlation="rx-open-s")).result["saleId"]
    sent = _upload(client, phone, saleId=sid, note="Dr Shah, 12 Oct")
    assert sent.status_code == 200, sent.text
    assert sent.json()["billNo"] == "" and sent.json()["replayed"] is False        # not settled yet: no bill number

    cb.dispatch(Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 10}, correlation="rx-open-a"))
    bill_no = cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "cash"}, correlation="rx-open-x")).result["billNo"]
    [found] = qb.dispatch(Query(name="prescription.get", params={"billNo": bill_no})).data
    assert (found["saleId"], found["billNo"], found["note"], found["size"]) == (sid, bill_no, "Dr Shah, 12 Oct", len(_JPEG))
    assert found["device"] == "dev-phone-9"


def test_a_prescription_for_a_settled_bill_knows_its_number_at_once(shop):
    client, container, phone, pc = shop
    sid, bill_no = _settled_sale(container, "late")
    assert _upload(client, phone, saleId=sid).json()["billNo"] == bill_no
    assert _upload(client, phone, billNo=bill_no, prescriptionId="rx-photo-0002").status_code == 200
    got = container["query_bus"].dispatch(Query(name="prescription.get", params={"billNo": bill_no})).data
    assert len(got) == 2                                                          # a bill may carry more than one photo


def test_only_a_shop_pc_can_look_at_a_prescription(shop):
    client, container, phone, pc = shop
    sid, _ = _settled_sale(container, "view")
    _upload(client, phone, saleId=sid)
    assert client.get("/prescriptions/rx-photo-0001/photo", headers=phone).status_code == 403     # a phone only uploads
    seen = client.get("/prescriptions/rx-photo-0001/photo", headers=pc)
    assert seen.status_code == 200 and seen.content == _JPEG
    assert seen.headers["cache-control"] == "private, no-store"
    assert client.get("/prescriptions/rx-photo-9999/photo", headers=pc).status_code == 404


def test_a_resend_keeps_the_first_photo_and_one_record(shop):
    client, container, phone, pc = shop
    sid, _ = _settled_sale(container, "again")
    first = _upload(client, phone, saleId=sid)
    again = client.post("/prescriptions", headers=phone, json={
        "prescriptionId": "rx-photo-0001", "saleId": sid, "photo": base64.b64encode(b"\xff\xd8\xff\xe0" + b"X" * 50).decode()})
    assert again.json()["replayed"] is True
    assert client.get("/prescriptions/rx-photo-0001/photo", headers=pc).content == _JPEG
    assert len(container["query_bus"].dispatch(Query(name="prescription.get", params={"saleId": sid})).data) == 1


def test_bad_uploads_are_refused(shop):
    client, container, phone, pc = shop
    sid, _ = _settled_sale(container, "bad")
    assert _upload(client, phone).status_code == 422                                               # no bill named
    assert client.post("/prescriptions", headers=phone, json={"prescriptionId": "rx-photo-0003", "saleId": sid,
                                                              "photo": base64.b64encode(b"not a jpeg").decode()}).status_code == 400
    assert client.post("/prescriptions", headers=phone, json={"prescriptionId": "rx-photo-0003", "saleId": sid,
                                                              "photo": "%%%"}).status_code == 400
    assert _upload(client, phone, saleId=sid, prescriptionId="../../etc/x").status_code in (400, 422)   # no path of the caller's choosing
    assert client.post("/prescriptions", json={"prescriptionId": "rx-photo-0004", "saleId": sid,
                                               "photo": base64.b64encode(_JPEG).decode()}).status_code in (401, 403)
