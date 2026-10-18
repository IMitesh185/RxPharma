"""A phone as the microphone: what it heard reaches the PC counter as words to confirm, and nothing more."""
from __future__ import annotations

import httpx
import pytest

from rxpharma.contracts.envelopes import Query
from rxpharma.kernel import access
from rxpharma.kernel import voice_inbox as vi
from rxpharma.kernel.voice_inbox import VoiceInbox

from tests.test_device_pairing import _FakeLan, _pair, _remote, _start_pairing  # noqa: F401  (shared pairing helpers)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# ---- the mailbox ---------------------------------------------------------------------------

def test_words_are_taken_once_oldest_first():
    box = VoiceInbox(Clock())
    assert box.put("main", "ph-1", "utt-00000001", "dolo 650", "hi-IN", []) == "queued"
    assert box.put("main", "ph-1", "utt-00000002", "crocin", "hi-IN", ["krosin"]) == "queued"
    assert box.take("main")["text"] == "dolo 650"
    assert box.take("main")["alternatives"] == ["krosin"]
    assert box.take("main") is None


def test_a_resent_request_is_one_request():
    box = VoiceInbox(Clock())
    assert box.put("main", "ph-1", "utt-00000001", "dolo 650", "hi-IN", []) == "queued"
    assert box.put("main", "ph-1", "utt-00000001", "dolo 650", "hi-IN", []) == "duplicate"
    assert box.waiting("main") == 1


def test_words_nobody_took_in_time_are_dropped_not_acted_on_later():
    clock = Clock()
    box = VoiceInbox(clock)
    box.put("main", "ph-1", "utt-00000001", "dolo 650", "hi-IN", [])
    clock.now += vi.TTL_S + 1
    assert box.take("main") is None


def test_each_station_has_its_own_words_and_a_device_cannot_flood():
    box = VoiceInbox(Clock())
    box.put("main", "ph-1", "utt-00000001", "dolo", "hi-IN", [])
    assert box.take("back") is None
    results = [box.put("main", "ph-2", f"utt-flood-{i:04d}", "x", "hi-IN", []) for i in range(vi.PER_MINUTE + 3)]
    assert results.count("queued") == vi.PER_MINUTE and results[-1] == "too_fast"


# ---- through the server --------------------------------------------------------------------

def _paired_phone(lan_client, monkeypatch):
    code = _start_pairing(lan_client)["code"]
    phone = _remote(lan_client, monkeypatch)
    body = _pair(phone, code).json()
    return phone, body, {"Authorization": f"Device {body['key']}"}


@pytest.fixture
def lan_client(client):
    client.app.state.lan = _FakeLan()
    return client


def _as_shop_pc(monkeypatch):
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1", "testclient"})


def test_what_a_phone_hears_reaches_the_shop_pc_once(lan_client, monkeypatch):
    phone, _, auth = _paired_phone(lan_client, monkeypatch)
    sent = phone.post("/voice/heard", headers=auth, json={
        "utteranceId": "utt-abcdef01", "text": "  ditor   5 ", "lang": "hi-IN", "alternatives": ["ditor 5", "dytor 5", "dytor 5", ""]})
    assert sent.status_code == 200 and sent.json() == {"ok": True, "state": "queued"}
    assert phone.post("/voice/heard", headers=auth, json={
        "utteranceId": "utt-abcdef01", "text": "ditor 5", "lang": "hi-IN"}).json()["state"] == "duplicate"

    _as_shop_pc(monkeypatch)
    taken = lan_client.get("/voice/next").json()["item"]
    assert (taken["text"], taken["lang"], taken["alternatives"]) == ("ditor 5", "hi-IN", ["dytor 5"])
    assert lan_client.get("/voice/next").json() == {"item": None}


def test_the_pc_counter_is_told_at_once(lan_client, monkeypatch):
    phone, _, auth = _paired_phone(lan_client, monkeypatch)
    feed = lan_client.app.state.container["changes"]
    before = feed.latest
    phone.post("/voice/heard", headers=auth, json={"utteranceId": "utt-abcdef02", "text": "dolo 650", "lang": "en-IN"})
    notice = [n for n in feed._recent if n["seq"] > before][-1]
    assert (notice["aggregate"], notice["id"], notice["type"]) == ("voice", "main", "Heard")
    assert "voice:main" in notice["topics"]


def test_a_phone_cannot_take_words_and_cannot_send_nonsense(lan_client, monkeypatch):
    phone, _, auth = _paired_phone(lan_client, monkeypatch)
    assert phone.get("/voice/next", headers=auth).status_code == 403
    for bad in ({"utteranceId": "utt-abcdef03", "text": "dolo", "lang": "fr-FR"},
                {"utteranceId": "utt-abcdef03", "text": "   ", "lang": "hi-IN"},
                {"utteranceId": "x", "text": "dolo", "lang": "hi-IN"},
                {"utteranceId": "utt-abcdef03", "text": "a" * 301, "lang": "hi-IN"},
                {"utteranceId": "utt-abcdef03", "text": "dolo", "lang": "hi-IN", "alternatives": ["a"] * 6}):
        assert phone.post("/voice/heard", headers=auth, json=bad).status_code in (400, 422), bad


def test_a_phone_that_is_not_paired_is_refused(lan_client, monkeypatch):
    phone = _remote(lan_client, monkeypatch)
    sent = phone.post("/voice/heard", json={"utteranceId": "utt-abcdef04", "text": "dolo", "lang": "hi-IN"})
    assert sent.status_code in (401, 403)


def test_the_words_never_touch_a_bill_or_stock(lan_client, monkeypatch):
    from sqlalchemy import func, select
    from rxpharma.kernel.event_store import EventRow
    phone, _, auth = _paired_phone(lan_client, monkeypatch)
    db = lan_client.app.state.container["db"]

    def events() -> int:
        with db.begin() as s:
            return s.execute(select(func.count()).select_from(EventRow)).scalar_one()

    before = events()
    phone.post("/voice/heard", headers=auth, json={"utteranceId": "utt-abcdef05", "text": "dolo 650 ten strips", "lang": "hi-IN"})
    assert events() == before


# ---- reading the engine's other guesses ----------------------------------------------------

def _ask(qb, text, alternatives=None):
    params = {"text": text} if alternatives is None else {"text": text, "alternatives": alternatives}
    return qb.dispatch(Query(name="inventory.interpretSpoken", params=params)).data


def test_a_clearly_better_reading_is_used_and_the_first_is_kept_otherwise(seeded):
    qb = seeded["query_bus"]
    chosen = _ask(qb, "zorbix 650", ["dolo 650", "doh low"])
    assert chosen["alternative"] == 1 and chosen["heard"] == "dolo 650" and chosen["candidates"][0]["productId"] == "prod-dolo"
    kept = _ask(qb, "dolo 650", ["crocin 650"])
    assert kept["alternative"] == 0 and kept["heard"] == "dolo 650"
    assert _ask(qb, "dolo 650")["alternative"] == 0
    assert _ask(qb, "zorbix 650", ["glorp 5"])["decision"] == "no_match"
