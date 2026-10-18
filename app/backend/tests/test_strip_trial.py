"""Strip-reader trials + the network gate.

These cover the instrument we point at a real bill before any hardware is bought,
and the passcode that has to exist before the backend is reachable from anything
but the shop PC itself.
"""
from __future__ import annotations

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contexts.mailbox import ocr as ocr_mod
from rxpharma.contexts.mailbox.crypto import DpapiCrypto
from rxpharma.contexts.mailbox.parser import FileBillParser
from rxpharma.contexts.mailbox.service import MailFetchService
from rxpharma.contexts.receiving.trials import StripTrialService, reads_a_whole_strip
from rxpharma.kernel import access
from rxpharma.kernel.ports import FetchedBill

_BILL = (
    b"Invoice No,INV-9001\n"
    b"Distributor,AMI Enterprises\n"
    b"Product,Batch,Expiry,Qty,MRP,Rate,Amount\n"
    b"Dolo 650,DL650-A,2027-03,10,32.00,24.50,245.00\n"
    b"Crocin 650,CR650-B,2027-06,6,49.54,38.00,228.00\n"
    b"Digene Bottle,DG-01,2026-12,2,138.00,110.00,220.00\n"
    b"Grand Total,,,,,,693.00\n"
)


class _Fetcher:
    def __init__(self, bills):  # noqa: ANN001
        self._bills = bills

    def fetch_bills(self, creds, allow, limit=50):  # noqa: ANN001
        return list(self._bills)


@pytest.fixture
def bill(container, tmp_path):  # noqa: ANN001
    """A parsed bill on file — the candidate set every trial is matched against."""
    cb, qb = container["command_bus"], container["query_bus"]
    cb.dispatch(Command(name="distributor.upsert",
                        payload={"name": "AMI Enterprises", "email": "billing@ami.example"},
                        correlation="d-1"))
    cb.dispatch(Command(name="mailbox.configure",
                        payload={"address": "shop@gmail.com", "appPassword": "abcd efgh ijkl mnop"},
                        correlation="cfg-1"))
    fetched = FetchedBill(uid="t::bill.csv", sender="AMI Enterprises <billing@ami.example>",
                          subject="Invoice INV-9001", received_at="2026-08-11T10:00:00",
                          filename="bill.csv", fmt="csv", content=_BILL)
    MailFetchService(container["db"], cb, qb, DpapiCrypto(), _Fetcher([fetched]),
                     FileBillParser(), str(tmp_path / "bills_in")).fetch_once()
    rows = qb.dispatch(Query(name="mailbox.getInbound", params={})).data
    return rows[0]["fetchId"]


def _fake_ocr(monkeypatch, text: str) -> None:
    """Stand in for the camera — the pixels are not what these tests are about."""
    def fake(data, accept=None, max_side=None):  # noqa: ANN001, ARG001
        return ocr_mod.OcrRun(read=ocr_mod.OcrRead(text=text), angle=90, rotations=2,
                              prepare_ms=5, ocr_ms=900, width=2000, height=1500)
    monkeypatch.setattr(ocr_mod, "ocr_image", fake)


def test_reading_stops_only_when_both_fields_are_found():
    """A batch alone can never end the search: one wrong character is equally likely
    to be a misread or a different batch, and only the expiry separates them."""
    assert reads_a_whole_strip("B.NO. DL650-A  EXP 03/27")
    assert not reads_a_whole_strip("B.NO. DL650-A")
    assert not reads_a_whole_strip("EXP 03/27")


def test_a_photo_becomes_a_trial_matched_to_the_bills_batch(container, bill, monkeypatch):  # noqa: ANN001
    _fake_ocr(monkeypatch, "DOLO 650\nB.NO. DL650-A\nEXP. 03/27\nM.R.P. 32.00")
    svc = StripTrialService(container["db"], container["query_bus"])

    trial = svc.read(b"jpeg-bytes", filename="strip1.jpg", fetch_id=bill)

    assert trial["batch"] == "DL650-A"
    assert trial["exp"] == "03/27"
    assert trial["mrp"] == 3200
    assert trial["matchedBatch"] == "DL650-A"
    assert trial["matchedName"] == "Dolo 650"
    assert trial["verdict"] == "confident"
    assert trial["candidates"] == 3
    assert trial["expiryAgrees"] == "yes"      # bill says 2027-03, strip says 03/27
    assert trial["totalMs"] >= 0 and trial["rotations"] == 2
    assert svc.trials()[0]["trialId"] == trial["trialId"]


def test_a_near_batch_is_only_a_suggestion_even_when_expiry_agrees(container, bill, monkeypatch):  # noqa: ANN001
    _fake_ocr(monkeypatch, "B.NO. DL65O-A\nEXP. 03/27")     # letter O read for a zero
    svc = StripTrialService(container["db"], container["query_bus"])

    trial = svc.read(b"x", fetch_id=bill)

    assert trial["batch"] != "DL650-A"          # the read itself is wrong
    assert trial["matchedBatch"] == "DL650-A"   # the answer is still right
    assert trial["expiryAgrees"] == "yes"
    assert trial["verdict"] == "check"


def test_a_near_batch_with_a_different_expiry_is_flagged_not_accepted(container, bill, monkeypatch):  # noqa: ANN001
    """The dangerous case. Batches from one maker run in sequence, so a genuine
    mis-send also differs by a character — only a mismatched expiry tells them apart."""
    _fake_ocr(monkeypatch, "B.NO. DL650-B\nEXP. 09/29")
    svc = StripTrialService(container["db"], container["query_bus"])

    trial = svc.read(b"x", fetch_id=bill)

    assert trial["matchedBatch"] == "DL650-A"
    assert trial["expiryAgrees"] == "no"
    assert trial["verdict"] == "check"


def test_a_strip_that_is_not_on_the_bill_is_refused(container, bill, monkeypatch):  # noqa: ANN001
    _fake_ocr(monkeypatch, "B.NO. ZZ9999X\nEXP. 01/30")
    svc = StripTrialService(container["db"], container["query_bus"])

    trial = svc.read(b"x", fetch_id=bill)

    assert trial["verdict"] == "unmatched"
    assert trial["matchedBatch"] == ""


def test_an_unreadable_photo_reports_nothing_rather_than_guessing(container, bill, monkeypatch):  # noqa: ANN001
    _fake_ocr(monkeypatch, "")
    svc = StripTrialService(container["db"], container["query_bus"])

    trial = svc.read(b"x", fetch_id=bill)

    assert trial["batch"] == "" and trial["exp"] == ""
    assert trial["matchedBatch"] == ""


def test_judging_records_why_it_failed_and_the_summary_adds_up(container, bill, monkeypatch):  # noqa: ANN001
    """The failure REASON is the number that decides the hardware — the same miss
    rate means fit a polariser, add light, or abandon wave-through."""
    svc = StripTrialService(container["db"], container["query_bus"])
    _fake_ocr(monkeypatch, "B.NO. DL650-A\nEXP. 03/27")
    good = svc.read(b"x", fetch_id=bill)
    _fake_ocr(monkeypatch, "")
    bad = svc.read(b"x", fetch_id=bill)

    svc.judge(good["trialId"], True)
    svc.judge(bad["trialId"], False, reason="covered", truth_batch="CR650-B")

    got = svc.summary()
    assert got["total"] == 2
    assert got["bothFields"] == 1
    assert got["judged"] == 2 and got["correct"] == 1
    assert got["reasons"] == {"covered": 1}
    assert svc.judge("nope", True) == {"ok": False, "reason": "not_found"}


def test_a_trial_without_a_bill_still_reads_the_strip(container, monkeypatch):  # noqa: ANN001
    """Photographing a strip with no bill selected must not fail — it simply has
    nothing to match against."""
    _fake_ocr(monkeypatch, "B.NO. HTN109A\nEXP. 05/27")
    svc = StripTrialService(container["db"], container["query_bus"])

    trial = svc.read(b"x")

    assert trial["batch"] == "HTN109A"
    assert trial["candidates"] == 0 and trial["verdict"] == ""


# --- the network gate -------------------------------------------------------

def test_the_passcode_is_hashed_never_stored(container):  # noqa: ANN001
    access.set_passcode(container["db"], "sunrise-42")

    with container["db"].session() as s:
        row = s.get(access.AccessRow, "main")
    assert "sunrise-42" not in row.digest and "sunrise-42" not in row.salt
    assert access.verify_passcode(container["db"], "sunrise-42")
    assert not access.verify_passcode(container["db"], "sunrise-43")


def test_a_short_passcode_is_refused(container):  # noqa: ANN001
    with pytest.raises(ValueError):
        access.set_passcode(container["db"], "12345")
    assert not access.is_configured(container["db"])


def test_tokens_expire_and_can_be_revoked():
    store = access.TokenStore(ttl=-1)
    token, _ = store.issue()
    assert not store.check(token)             # already past its life

    store = access.TokenStore(ttl=60)
    token, ttl = store.issue()
    assert ttl == 60 and store.check(token)
    store.revoke(token)
    assert not store.check(token)
    assert not store.check("")


def test_repeated_wrong_passcodes_are_slowed_down():
    limiter = access.AttemptLimiter(max_fails=2, lockout=30)
    assert limiter.locked_for("1.2.3.4") == 0
    limiter.record_failure("1.2.3.4")
    assert limiter.locked_for("1.2.3.4") == 0
    limiter.record_failure("1.2.3.4")
    assert limiter.locked_for("1.2.3.4") > 0
    limiter.record_success("1.2.3.4")
    assert limiter.locked_for("1.2.3.4") == 0


def test_this_machine_still_needs_no_passcode(client):  # noqa: ANN001
    assert client.get("/health").json()["ok"]
    assert client.post("/query", json={"name": "distributor.getMaster", "params": {}}).status_code == 200


def test_another_device_is_refused_until_it_signs_in(client, monkeypatch):  # noqa: ANN001
    """Fail-closed: with no passcode set, off-machine callers are refused outright
    rather than waved through."""
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1"})     # pretend we are on the LAN
    client.base_url = "https://testserver"
    body = {"name": "distributor.getMaster", "params": {}}

    assert client.post("/query", json=body).status_code == 403

    access.set_passcode(client.app.state.container["db"], "sunrise-42")
    assert client.post("/query", json=body).status_code == 401

    assert client.post("/auth/login", json={"passcode": "nope"}).status_code == 401
    token = client.post("/auth/login", json={"passcode": "sunrise-42"}).json()["token"]
    assert client.post("/query", json=body, headers={"Authorization": f"Bearer {token}"}).status_code == 200

    # The page itself stays reachable — it is only markup, and it asks for the passcode.
    assert client.get("/capture").status_code == 200
