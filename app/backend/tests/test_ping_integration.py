def test_ping_roundtrip_and_replay(client):
    r = client.post("/command", json={"name": "admin.ping", "payload": {"note": "hello"}, "correlation": "c1"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert body["replayed"] is False
    assert len(body["events"]) == 1

    q = client.post("/query", json={"name": "admin.getPings", "params": {}})
    assert q.status_code == 200, q.text
    data = q.json()
    assert data["data"][0]["note"] == "hello"
    assert data["asOfHlc"]

    # idempotent replay through the IPC boundary
    r2 = client.post("/command", json={"name": "admin.ping", "payload": {"note": "hello"}, "correlation": "c1"})
    assert r2.json()["replayed"] is True


def test_unknown_command_is_404(client):
    r = client.post("/command", json={"name": "admin.nope", "payload": {}, "correlation": "z"})
    assert r.status_code == 404
    assert r.json()["code"] == "UNKNOWN_COMMAND"


def test_health_is_offline(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["offline"] is True
