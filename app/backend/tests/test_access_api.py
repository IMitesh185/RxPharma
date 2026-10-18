from __future__ import annotations

import pytest

from rxpharma.kernel import access


@pytest.fixture
def remote(client, monkeypatch):
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1"})
    client.base_url = "https://testserver"
    return client


def sign_in(client):
    access.set_passcode(client.app.state.container["db"], "test-passcode")
    response = client.post("/auth/login", json={"passcode": "test-passcode"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return {"Authorization": "Bearer " + response.json()["token"]}


@pytest.mark.parametrize("method,path", [
    ("POST", "/command"), ("POST", "/query"), ("POST", "/mailbox/fetch"),
    ("POST", "/mailbox/bring-in/unknown"), ("POST", "/auth/logout"),
    ("GET", "/docs"), ("GET", "/openapi.json"),
])
def test_all_operational_endpoints_require_access(remote, method, path):
    assert remote.request(method, path).status_code == 403
    access.set_passcode(remote.app.state.container["db"], "test-passcode")
    assert remote.request(method, path).status_code == 401
    assert remote.request(method, path, headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_lan_access_requires_encrypted_transport(remote):
    headers = sign_in(remote)
    remote.base_url = "http://testserver"
    assert remote.post("/auth/login", json={"passcode": "test-passcode"}).status_code == 403
    assert remote.post("/mailbox/fetch", headers=headers).status_code == 403
    assert remote.get("/health").status_code == 200


def test_logout_and_expired_tokens_cannot_access_data(remote):
    headers = sign_in(remote)
    assert remote.post("/mailbox/fetch", headers=headers).status_code == 200
    assert remote.post("/auth/logout", headers=headers).status_code == 200
    assert remote.post("/mailbox/fetch", headers=headers).status_code == 401
    store = access.TokenStore(ttl=-1)
    remote.app.state.container["tokens"] = store
    expired, _ = store.issue()
    assert remote.post("/mailbox/fetch", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_login_attempt_limit_is_enforced_by_the_endpoint(remote):
    access.set_passcode(remote.app.state.container["db"], "test-passcode")
    remote.app.state.container["login_limiter"] = access.AttemptLimiter(max_fails=2)
    for _ in range(2):
        assert remote.post("/auth/login", json={"passcode": "wrong"}).status_code == 401
    blocked = remote.post("/auth/login", json={"passcode": "test-passcode"})
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_the_old_camera_endpoints_are_gone(client):
    for method, path in (("GET", "/capture"), ("POST", "/strip/read"), ("GET", "/strip/bills"), ("POST", "/receiving/scans")):
        assert client.request(method, path).status_code in (404, 405)


def test_preflight_accepts_authorization_header(remote):
    response = remote.options("/query", headers={
        "Origin": "https://localhost:5173",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    })
    assert response.status_code == 200
    assert "authorization" in response.headers["access-control-allow-headers"].lower()