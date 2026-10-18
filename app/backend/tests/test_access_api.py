from __future__ import annotations

import pytest

from rxpharma.contexts.mailbox import ocr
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
    ("POST", "/mailbox/bring-in/unknown"), ("POST", "/strip/read"),
    ("POST", "/strip/trials/read"), ("POST", "/strip/judge"), ("POST", "/auth/logout"),
    ("GET", "/strip/bills"), ("GET", "/strip/trials"), ("GET", "/strip/summary"),
    ("GET", "/strip/export"), ("GET", "/docs"), ("GET", "/openapi.json"),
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
    assert remote.get("/strip/bills", headers=headers).status_code == 403
    assert remote.get("/health").status_code == 200


def test_logout_and_expired_tokens_cannot_access_data(remote):
    headers = sign_in(remote)
    assert remote.get("/strip/bills", headers=headers).status_code == 200
    assert remote.post("/auth/logout", headers=headers).status_code == 200
    assert remote.get("/strip/bills", headers=headers).status_code == 401
    store = access.TokenStore(ttl=-1)
    remote.app.state.container["tokens"] = store
    expired, _ = store.issue()
    assert remote.get("/strip/bills", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_login_attempt_limit_is_enforced_by_the_endpoint(remote):
    access.set_passcode(remote.app.state.container["db"], "test-passcode")
    remote.app.state.container["login_limiter"] = access.AttemptLimiter(max_fails=2)
    for _ in range(2):
        assert remote.post("/auth/login", json={"passcode": "wrong"}).status_code == 401
    blocked = remote.post("/auth/login", json={"passcode": "test-passcode"})
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_capture_trial_can_be_read_judged_and_exported(remote, monkeypatch):
    headers = sign_in(remote)
    monkeypatch.setattr(ocr, "ocr_image", lambda *args, **kwargs: ocr.OcrRun(
        read=ocr.OcrRead(text="B.NO. AB1234 EXP 04/28"), angle=0, rotations=1,
        prepare_ms=1, ocr_ms=2, width=1000, height=800,
    ))
    assert remote.get("/capture").status_code == 200
    response = remote.post("/strip/trials/read?filename=test.jpg", content=b"image", headers=headers)
    assert response.status_code == 200
    trial = response.json()
    assert trial["batch"] == "AB1234"
    judged = remote.post("/strip/judge", headers=headers, json={"trialId": trial["trialId"], "correct": True})
    assert judged.json()["ok"]
    assert remote.get("/strip/summary", headers=headers).json()["correct"] == 1
    assert remote.get("/strip/export", headers=headers).json()[0]["trialId"] == trial["trialId"]


def test_image_parameters_are_validated_before_ocr(client):
    assert client.post("/strip/read?maxSide=invalid", content=b"x").status_code == 422
    assert client.post("/strip/read?maxSide=100000", content=b"x").status_code == 422
    assert client.post("/strip/read", content=b"").status_code == 400


def test_preflight_accepts_authorization_header(remote):
    response = remote.options("/query", headers={
        "Origin": "https://localhost:5173",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    })
    assert response.status_code == 200
    assert "authorization" in response.headers["access-control-allow-headers"].lower()