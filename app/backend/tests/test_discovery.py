"""A phone finds the shop server again after its address changes, and the two
check they can work together before doing anything."""
from __future__ import annotations

import os
import time

import pytest

from rxpharma import API_LEVEL, MIN_DEVICE_API
from rxpharma.kernel import access, network
from rxpharma.kernel.discovery import SERVICE, Announcer


def test_health_tells_a_phone_which_server_and_api_it_is_talking_to(client):
    body = client.get("/health").json()
    assert body["ok"] and body["api"] == API_LEVEL and body["minDeviceApi"] == MIN_DEVICE_API
    assert body["server"] == network.server_name()


def test_a_phone_app_too_old_for_this_server_is_told_to_update(client, monkeypatch):
    key = client.app.state.container["devices"].pair("dev-old", "phone", "Old phone", "Ramesh")
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1"})
    client.base_url = "https://testserver"
    auth = {"Authorization": f"Device {key}"}
    old = client.get("/me", headers={**auth, "X-RxPharma-Device-Api": str(MIN_DEVICE_API - 1)})
    assert old.status_code == 426 and "Update the RxPharma app" in old.json()["message"]
    current = client.get("/me", headers={**auth, "X-RxPharma-Device-Api": str(API_LEVEL)})
    assert current.status_code == 200


def test_the_firewall_state_is_reported_without_administrator_rights():
    assert network.firewall_rule_state() in {"present", "missing", "unknown"}


def test_local_addresses_are_private_ipv4_only():
    import ipaddress
    for address in network.local_addresses():
        ip = ipaddress.ip_address(address)
        assert ip.version == 4 and ip.is_private and not ip.is_loopback


@pytest.mark.skipif(os.environ.get("RXPHARMA_NETWORK_TESTS") != "1",
                    reason="multicast on this machine's network; set RXPHARMA_NETWORK_TESTS=1")
def test_the_server_can_be_found_by_name_on_the_shop_network():
    from zeroconf import IPVersion, Zeroconf

    if not network.local_addresses():
        pytest.skip("no shop-network address on this machine")
    announcer = Announcer()
    announcer.start(18766, "ab" * 32)
    try:
        deadline = time.monotonic() + 10
        while not announcer.announcing and time.monotonic() < deadline:
            time.sleep(0.1)
        assert announcer.announcing
        browser = Zeroconf(ip_version=IPVersion.V4Only)
        try:
            info = browser.get_service_info(SERVICE, f"{network.server_name()}.{SERVICE}", timeout=5000)
        finally:
            browser.close()
        assert info is not None and info.port == 18766
        assert info.properties[b"cert"] == b"ab" * 8
    finally:
        announcer.stop()
