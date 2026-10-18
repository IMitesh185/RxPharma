"""Pairing a phone with the shop, and what a paired phone may do.

The phone scans a QR on the shop PC's screen, trades its one-time code for a device
key, and from then on every request it makes is attributed to it and limited to
scanner work. A lost phone is removed from the PC and stops working at once.
"""
from __future__ import annotations

import json
import ssl
import time

import httpx
import pytest

from rxpharma.contracts.envelopes import Command
from rxpharma.kernel import access
from rxpharma.kernel.devices import PairingCodes
from rxpharma.kernel.event_store import EventStore
from rxpharma.kernel.tls import ensure_certificate


class _FakeLan:
    """Pairing logic without opening a real port (the real listener has its own test)."""

    running = True
    port = 8766

    def status(self) -> dict:
        return {"enabled": True, "running": True, "port": 8766, "hosts": ["192.168.1.20"],
                "serverName": "SHOP-PC", "certSha256": "ab" * 32}

    def stop(self) -> None:
        pass


def _remote(client, monkeypatch):
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1"})
    client.base_url = "https://testserver"
    return client


def _start_pairing(client, kind="phone") -> dict:
    r = client.post("/devices/pairing", json={"kind": kind})
    assert r.status_code == 200, r.text
    return r.json()


def _pair(client, code, name="Ramesh's phone", owner="Ramesh"):
    return client.post("/pair", json={"code": code, "name": name, "owner": owner})


@pytest.fixture
def lan_client(client):
    """A client whose app believes phones are allowed on this PC."""
    client.app.state.lan = _FakeLan()
    return client


def test_the_qr_carries_where_to_find_the_server_and_how_to_trust_it(lan_client):
    started = _start_pairing(lan_client)
    qr = json.loads(started["qr"])
    assert qr == {"rx": 1, "server": "SHOP-PC", "hosts": ["192.168.1.20"], "port": 8766,
                  "cert": "ab" * 32, "code": started["code"], "kind": "phone", "station": "main"}
    assert started["expiresIn"] == 120


def test_a_phone_pairs_once_and_is_known_by_its_key(lan_client, monkeypatch):
    code = _start_pairing(lan_client)["code"]
    phone = _remote(lan_client, monkeypatch)
    paired = _pair(phone, code)
    assert paired.status_code == 200 and paired.headers["cache-control"] == "no-store"
    body = paired.json()
    assert body["scope"] == "scanner" and body["owner"] == "Ramesh"

    me = phone.get("/me", headers={"Authorization": f"Device {body['key']}"})
    assert me.status_code == 200 and me.json()["deviceId"] == body["deviceId"]

    assert _pair(phone, code).status_code == 401              # the code worked once only


def test_pairing_is_started_only_from_the_shop_pc(lan_client, monkeypatch):
    phone = _remote(lan_client, monkeypatch)
    assert phone.post("/devices/pairing", json={"kind": "phone"}).status_code == 403
    assert phone.post("/network", json={"enabled": True}).status_code == 403


def test_an_expired_or_made_up_code_is_refused_and_guessing_is_slowed(lan_client, monkeypatch):
    container = lan_client.app.state.container
    container["pairing_codes"] = PairingCodes(ttl=-1)            # every code already expired
    code = _start_pairing(lan_client)["code"]
    phone = _remote(lan_client, monkeypatch)
    assert _pair(phone, code).status_code == 401
    container["pair_limiter"] = access.AttemptLimiter(max_fails=2)
    for _ in range(2):
        assert _pair(phone, "made-up-code-123").status_code == 401
    blocked = _pair(phone, "made-up-code-123")
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0


def _paired_phone(lan_client, monkeypatch) -> tuple[httpx.Client, dict, dict]:
    code = _start_pairing(lan_client)["code"]
    phone = _remote(lan_client, monkeypatch)
    body = _pair(phone, code).json()
    return phone, body, {"Authorization": f"Device {body['key']}"}


def test_a_phone_may_only_do_scanner_work(lan_client, monkeypatch):
    phone, _, auth = _paired_phone(lan_client, monkeypatch)
    sale = phone.post("/command", headers=auth, json={"name": "sale.start", "payload": {}, "correlation": "ph-1"})
    assert sale.status_code == 403 and sale.json()["code"] == "PERMISSION_DENIED"
    assert phone.post("/query", headers=auth, json={"name": "sale.getCounters", "params": {}}).status_code == 403
    assert phone.get("/devices", headers=auth).status_code == 403
    assert phone.post("/mailbox/fetch", headers=auth).status_code == 403
    ok = phone.post("/query", headers=auth, json={"name": "receiving.getOpenReceipts", "params": {}})
    assert ok.status_code == 200


def test_what_a_phone_does_is_recorded_as_that_phone_and_its_owner(lan_client, monkeypatch):
    container = lan_client.app.state.container
    cb = container["command_bus"]
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation="att-cat", payload={
        "productId": "prod-att", "brand": "Att", "molecule": "m", "strength": "1mg", "form": "tablet"}))
    r = cb.dispatch(Command(name="receiving.importInvoice", correlation="att-imp", payload={
        "distributor": "D", "invoiceNo": "ATT-1", "date": "2026-10-01",
        "lines": [{"medId": "prod-att", "orderedQty": 5, "batchNo": "B1", "exp": "2028-01-31", "mrp": 100, "rate": 70}]}))
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation="att-open",
                              payload={"invoiceId": r.result["invoiceId"]})).result["receiptId"]

    phone, body, auth = _paired_phone(lan_client, monkeypatch)
    sent = phone.post("/command", headers=auth, json={
        "name": "receiving.verifyLine", "correlation": "att-ver", "actor": "someone-else", "device": "forged",
        "payload": {"receiptId": rid, "lineId": r.result["lineIds"][0], "batchNo": "B1", "exp": "2028-01-31",
                    "mrp": 100, "receivedQty": 5}})
    assert sent.status_code == 200, sent.text
    with container["db"].session() as s:
        event = [e for e in EventStore.stream(s, "receipt", rid) if e.type == "LineVerified"][-1]
    assert (event.actor, event.device) == ("Ramesh", body["deviceId"])   # not what the request claimed


def test_a_phone_on_usb_is_still_only_a_phone(lan_client, monkeypatch):
    """A phone cabled to the PC (``adb reverse``) reaches it on loopback: its key still rules."""
    phone, body, auth = _paired_phone(lan_client, monkeypatch)
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1", "testclient"})   # arrives as a local caller
    local = phone.post("/command", headers=auth, json={"name": "sale.start", "payload": {}, "correlation": "usb-1"})
    assert local.status_code == 403
    assert phone.get("/devices", headers=auth).status_code == 403
    assert phone.get("/me", headers=auth).json()["deviceId"] == body["deviceId"]
    assert phone.get("/me", headers={"Authorization": "Device made-up.key"}).status_code == 401
    assert phone.get("/devices").status_code == 200                  # the shop PC itself, no key: as before


def test_a_removed_phone_stops_working_at_once(lan_client, monkeypatch):
    phone, body, auth = _paired_phone(lan_client, monkeypatch)
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1", "testclient"})   # back at the shop PC
    lan_client.base_url = "http://testserver"
    listed = lan_client.get("/devices").json()
    assert [d["deviceId"] for d in listed] == [body["deviceId"]] and listed[0]["revoked"] is False
    assert lan_client.post(f"/devices/{body['deviceId']}/revoke").json()["revoked"] is True

    phone = _remote(lan_client, monkeypatch)
    assert phone.get("/me", headers=auth).status_code == 401
    with lan_client.app.state.container["db"].session() as s:
        types = [e.type for e in EventStore.stream(s, "device", body["deviceId"])]
    assert types == ["DevicePaired", "DeviceRevoked"]


def test_pairing_survives_a_restart_of_the_backend(lan_client, monkeypatch, db_url):
    _, body, _ = _paired_phone(lan_client, monkeypatch)
    from rxpharma.api import build_container
    restarted = build_container(db_url)
    assert restarted["devices"].resolve(body["key"])["deviceId"] == body["deviceId"]
    assert restarted["devices"].resolve(body["key"][:-2] + "xx") is None      # a wrong secret is nobody


def test_device_audit_commands_cannot_be_sent_directly(client):
    r = client.post("/command", json={"name": "device.recordPaired", "payload": {"deviceId": "x"}, "correlation": "fake"})
    assert r.status_code == 403


def test_the_certificate_is_made_once_and_its_key_is_encrypted(tmp_path):
    first = ensure_certificate(str(tmp_path))
    second = ensure_certificate(str(tmp_path))
    assert first.sha256 == second.sha256 and len(first.sha256) == 64
    assert b"ENCRYPTED PRIVATE KEY" in (tmp_path / "server.key").read_bytes()


def test_the_shop_network_listener_serves_https_with_the_pinned_certificate(client, tmp_path):
    """The real listener: a phone connecting over the network sees exactly the
    certificate whose fingerprint the pairing QR carried."""
    from rxpharma.api.lan import LanListener
    import hashlib

    lan = LanListener(client.app, client.app.state.container["db"], str(tmp_path), announce=False)
    port = lan.start(0)
    try:
        assert lan.running and port > 0
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE           # trust comes from the pin below, as on the phone
        import socket
        with socket.create_connection(("127.0.0.1", port), timeout=5) as raw:
            with context.wrap_socket(raw, server_hostname="shop") as tls:
                der = tls.getpeercert(binary_form=True)
        assert hashlib.sha256(der).hexdigest() == lan.certificate().sha256
        health = httpx.get(f"https://127.0.0.1:{port}/health", verify=False, timeout=5)
        assert health.status_code == 200
    finally:
        lan.stop()
    time.sleep(0.2)
    assert not lan.running
