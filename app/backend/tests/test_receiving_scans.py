"""Scans from phones on a receiving bill: every reading case gets an honest proposal,
nothing reaches stock without a person, and nothing photographed is left behind."""
from __future__ import annotations

import base64
import json
from types import SimpleNamespace

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contracts.errors import DomainRejection, ErrorCode
from rxpharma.kernel import access
from rxpharma.kernel.event_store import EventStore


def _product(cb, pid, brand, strength):  # noqa: ANN001
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation=f"sc-cat-{pid}", payload={
        "productId": pid, "brand": brand, "molecule": "mol", "strength": strength, "form": "tablet", "pack": "15s"}))


def _bill(cb, corr="sc", lines=None):  # noqa: ANN001
    lines = lines or [
        {"medId": "prod-dolo", "medName": "Dolo 650", "orderedQty": 10, "batchNo": "DL650A12",
         "exp": "2028-04-30", "mrp": 3360, "rate": 2300},
        {"medId": "prod-azi", "medName": "Azithral 500", "orderedQty": 5, "batchNo": "AZ5001",
         "exp": "2027-12-31", "mrp": 11950, "rate": 8000},
    ]
    r = cb.dispatch(Command(name="receiving.importInvoice", correlation=f"{corr}-imp", payload={
        "distributor": "Medico", "invoiceNo": f"INV-{corr}", "date": "2026-10-01", "lines": lines}))
    rid = cb.dispatch(Command(name="receiving.openReceipt", correlation=f"{corr}-open",
                              payload={"invoiceId": r.result["invoiceId"]})).result["receiptId"]
    return rid, r.result["lineIds"]


@pytest.fixture
def shop(container):
    cb = container["command_bus"]
    _product(cb, "prod-dolo", "Dolo 650", "650mg")
    _product(cb, "prod-azi", "Azithral 500", "500mg")
    _product(cb, "prod-crocin", "Crocin 650", "650mg")
    return container


def _strip(brand="DOLO 650", batch="DL650A12", exp="04/2028", mrp="33.60") -> str:
    return "\n".join([brand, "Paracetamol Tablets IP", f"B.No. {batch}", f"EXP. {exp}", f"M.R.P. Rs.{mrp}",
                      "Store below 30C"])


def _scan(cb, rid, scan_id, text, **extra):  # noqa: ANN001
    return cb.dispatch(Command(name="receiving.recordScan", correlation=f"scan-{scan_id}",
                               payload={"scanId": scan_id, "receiptId": rid, "text": text, **extra})).result


def test_a_strip_that_matches_its_line_exactly(shop):
    rid, (dolo, _) = _bill(shop["command_bus"])
    p = _scan(shop["command_bus"], rid, "scan-0001", _strip())["proposal"]
    assert (p["verdict"], p["lineId"], p["flags"]) == ("match", dolo, [])
    assert (p["batchNo"], p["exp"], p["mrp"]) == ("DL650A12", "04/28", 3360)


@pytest.mark.parametrize("strip,flag", [
    (_strip(batch="DL650B07"), "batch_differs"),        # the everyday case: a second batch in the line
    (_strip(mrp="35.00"), "mrp_differs"),
    (_strip(exp="05/2028"), "expiry_differs"),
    (_strip(batch="DL650B07", exp="01/2020"), "expired"),
])
def test_differences_from_the_bill_are_named_not_hidden(shop, strip, flag):
    rid, (dolo, _) = _bill(shop["command_bus"])
    p = _scan(shop["command_bus"], rid, "scan-0002", strip)["proposal"]
    assert p["verdict"] == "check" and p["lineId"] == dolo and flag in p["flags"]


def test_a_near_miss_of_the_billed_batch_names_it_so_a_person_can_choose(shop):
    rid, (dolo, _) = _bill(shop["command_bus"])
    p = _scan(shop["command_bus"], rid, "scan-0020", _strip(batch="DL650AI2"))["proposal"]
    assert p["verdict"] == "check" and p["lineId"] == dolo and "batch_differs" in p["flags"]
    assert (p["batchNo"], p["nearBatch"]) == ("DL650AI2", "DL650A12")    # both shown; the strip decides
    other = _scan(shop["command_bus"], rid, "scan-0021", _strip(batch="DL650B07"))["proposal"]
    assert other["nearBatch"] == ""                                      # a different batch is not a slip
    exact = _scan(shop["command_bus"], rid, "scan-0022", _strip())["proposal"]
    assert exact["nearBatch"] == ""


def test_a_medicine_not_on_this_bill_points_to_the_bill_it_is_on(shop):
    cb = shop["command_bus"]
    rid, _ = _bill(cb, "sc-a")
    other, (crocin,) = _bill(cb, "sc-b", lines=[{"medId": "prod-crocin", "medName": "Crocin 650", "orderedQty": 3,
                                                 "batchNo": "CR77", "exp": "2028-01-31", "mrp": 3000, "rate": 2000}])
    p = _scan(cb, rid, "scan-0003", _strip(brand="CROCIN 650", batch="CR77"))["proposal"]
    assert p["verdict"] == "not_on_bill" and p["lineId"] == ""
    assert p["elsewhere"]["receiptId"] == other and p["elsewhere"]["lineId"] == crocin


def test_the_same_medicine_on_two_lines_asks_which(shop):
    cb = shop["command_bus"]
    rid, (first, second) = _bill(cb, "sc-two", lines=[
        {"medId": "prod-dolo", "medName": "Dolo 650", "orderedQty": 10, "batchNo": "DL1", "exp": "2028-04-30", "mrp": 3360, "rate": 1},
        {"medId": "prod-dolo", "medName": "Dolo 650", "orderedQty": 10, "batchNo": "DL2", "exp": "2028-06-30", "mrp": 3360, "rate": 1},
    ])
    p = _scan(cb, rid, "scan-0004", _strip(batch="QQ999"))["proposal"]
    assert p["verdict"] == "ambiguous" and set(p["choices"]) == {first, second}
    hinted = _scan(cb, rid, "scan-0005", _strip(batch="QQ999"), lineHint=second)["proposal"]
    assert hinted["verdict"] == "ambiguous" and hinted["lineId"] == second   # a hint, still for a person
    exact = _scan(cb, rid, "scan-0006", _strip(batch="DL2", exp="06/2028"))["proposal"]
    assert (exact["verdict"], exact["lineId"]) == ("match", second)       # the batch decides when it can


def test_an_unreadable_strip_is_said_to_be_unread(shop):
    rid, _ = _bill(shop["command_bus"])
    p = _scan(shop["command_bus"], rid, "scan-0007", "%%%\n~~ ~~")["proposal"]
    assert p["verdict"] == "unread"


def test_a_scan_sent_twice_is_one_scan(shop):
    cb, db = shop["command_bus"], shop["db"]
    rid, _ = _bill(cb)
    _scan(cb, rid, "scan-0008", _strip())
    again = cb.dispatch(Command(name="receiving.recordScan", correlation="scan-0008-retry-other-corr",
                                payload={"scanId": "scan-0008", "receiptId": rid, "text": _strip()})).result
    assert again["duplicate"] is True
    assert (again["proposal"]["verdict"], again["status"]) == ("match", "proposed")   # the same answer again
    with db.session() as s:
        assert [e.type for e in EventStore.stream(s, "receipt", rid)].count("ScanProposed") == 1


def test_confirming_a_scan_records_the_batch_on_the_line_and_corrections_win(shop):
    cb, qb = shop["command_bus"], shop["query_bus"]
    rid, (dolo, _) = _bill(cb)
    _scan(cb, rid, "scan-0009", _strip(batch="DL65OA12"))       # OCR read O for 0
    cb.dispatch(Command(name="receiving.confirmScan", correlation="sc-conf-1", payload={
        "receiptId": rid, "scanId": "scan-0009", "lineId": dolo, "batchNo": "DL650A12", "exp": "04/28"}))
    receipt = qb.dispatch(Query(name="receiving.getReceipt", params={"id": rid})).data
    scan = receipt["scans"][0]
    assert scan["status"] == "confirmed" and scan["lineId"] == dolo
    assert scan["confirmed"] == {"batchNo": "DL650A12", "exp": "2028-04-30", "mrp": 3360, "receivedQty": 0}
    assert scan["batchNo"] == "DL65OA12"                         # what was read stays on the record
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.confirmScan", correlation="sc-conf-2", payload={
            "receiptId": rid, "scanId": "scan-0009", "lineId": dolo, "batchNo": "DL650A12", "exp": "04/28"}))
    assert e.value.code == ErrorCode.ILLEGAL_TRANSITION


def test_an_expired_strip_cannot_be_confirmed_into_the_bill(shop):
    cb = shop["command_bus"]
    rid, (dolo, _) = _bill(cb)
    _scan(cb, rid, "scan-0010", _strip(exp="01/2020"))
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.confirmScan", correlation="sc-exp", payload={
            "receiptId": rid, "scanId": "scan-0010", "lineId": dolo, "batchNo": "DL650A12", "exp": "01/20"}))
    assert e.value.code == ErrorCode.INVALID_EXPIRY


def _check_all(cb, rid, lines):  # noqa: ANN001
    for i, line in enumerate(lines):
        cb.dispatch(Command(name="receiving.verifyLine", correlation=f"sc-ver-{rid[-6:]}-{i}", payload={
            "receiptId": rid, "lineId": line, "batchNo": "B", "exp": "2028-01-31", "mrp": 100, "receivedQty": 1}))


def test_add_to_stock_waits_for_every_scan_to_be_decided(shop):
    cb = shop["command_bus"]
    rid, lines = _bill(cb)
    _check_all(cb, rid, lines)
    _scan(cb, rid, "scan-0011", _strip())
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.acceptGoods", correlation="sc-acc-1", payload={"receiptId": rid}))
    assert e.value.code == ErrorCode.SCANS_PENDING
    cb.dispatch(Command(name="receiving.discardScan", correlation="sc-disc", payload={
        "receiptId": rid, "scanId": "scan-0011", "reason": "scanned twice"}))
    cb.dispatch(Command(name="receiving.acceptGoods", correlation="sc-acc-2", payload={"receiptId": rid}))


def test_add_to_stock_waits_for_a_phone_that_still_holds_unsent_scans(shop):
    cb = shop["command_bus"]
    rid, lines = _bill(cb)
    _check_all(cb, rid, lines)
    shop["presence"].report(rid, {"deviceId": "dev-1", "name": "Ramesh's phone", "owner": "Ramesh"}, queued=3)
    with pytest.raises(DomainRejection) as e:
        cb.dispatch(Command(name="receiving.acceptGoods", correlation="sc-acc-3", payload={"receiptId": rid}))
    assert e.value.code == ErrorCode.SCANS_PENDING and "Ramesh's phone still has 3" in e.value.message
    shop["presence"].report(rid, {"deviceId": "dev-1", "name": "Ramesh's phone", "owner": "Ramesh"}, queued=0)
    cb.dispatch(Command(name="receiving.acceptGoods", correlation="sc-acc-4", payload={"receiptId": rid}))


def test_a_scan_for_a_bill_already_in_stock_is_refused(shop):
    cb = shop["command_bus"]
    rid, lines = _bill(cb)
    _check_all(cb, rid, lines)
    cb.dispatch(Command(name="receiving.acceptGoods", correlation="sc-acc-5", payload={"receiptId": rid}))
    with pytest.raises(DomainRejection) as e:
        _scan(cb, rid, "scan-0012", _strip())
    assert e.value.code == ErrorCode.ILLEGAL_TRANSITION


def test_a_manual_scan_is_the_person_picking_from_the_bill(shop):
    cb = shop["command_bus"]
    rid, (dolo, _) = _bill(cb)
    p = _scan(cb, rid, "scan-0013", "", manual=True, lineHint=dolo, batchNo="DL650A12", exp="04/28")["proposal"]
    assert (p["verdict"], p["lineId"], p["batchNo"]) == ("manual", dolo, "DL650A12")


_JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64


def test_a_phone_sends_a_scan_and_its_crop_over_the_shop_network(client, monkeypatch):
    container = client.app.state.container
    cb = container["command_bus"]
    _product(cb, "prod-dolo", "Dolo 650", "650mg")
    _product(cb, "prod-azi", "Azithral 500", "500mg")
    rid, (dolo, _) = _bill(cb, "sc-http")
    key = container["devices"].pair("dev-phone-1", "phone", "Ramesh's phone", "Ramesh")
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1"})
    client.base_url = "https://testserver"
    auth = {"Authorization": f"Device {key}"}

    sent = client.post("/receiving/scans", headers=auth, json={
        "scanId": "scan-http-1", "receiptId": rid, "text": _strip(batch="DL650B07"),
        "crop": base64.b64encode(_JPEG).decode(), "readerVersion": "ppocr-v3-mobile/1"})
    assert sent.status_code == 200, sent.text
    assert sent.json()["proposal"]["verdict"] == "check"
    crop = client.get(f"/receiving/scans/scan-http-1/crop?receiptId={rid}", headers=auth)
    assert crop.status_code == 200 and crop.content == _JPEG

    clean = client.post("/receiving/scans", headers=auth, json={
        "scanId": "scan-http-2", "receiptId": rid, "text": _strip(), "crop": base64.b64encode(_JPEG).decode()})
    assert clean.json()["proposal"]["verdict"] == "match"
    assert client.get(f"/receiving/scans/scan-http-2/crop?receiptId={rid}", headers=auth).status_code == 404

    with container["db"].session() as s:
        proposed = [e for e in EventStore.stream(s, "receipt", rid) if e.type == "ScanProposed"]
    assert {(e.device, e.actor) for e in proposed} == {("dev-phone-1", "Ramesh")}

    on = client.post("/receiving/presence", headers=auth, json={"receiptId": rid, "lineId": dolo, "queued": 2})
    assert on.json()["on"][0]["holdsUnsent"] is True


class _PcReader:
    """Stands in for this PC's background reader."""

    def __init__(self, text="", error=None):  # noqa: ANN001
        self.text, self.error, self.calls = text, error, []

    def read_image(self, data, *, priority, **options):  # noqa: ANN001, ANN201
        self.calls.append((data, priority, options))
        if self.error is not None:
            raise self.error
        return SimpleNamespace(read=SimpleNamespace(text=self.text))


def _phone(client, monkeypatch, corr):  # noqa: ANN001
    container = client.app.state.container
    cb = container["command_bus"]
    _product(cb, "prod-dolo", "Dolo 650", "650mg")
    _product(cb, "prod-azi", "Azithral 500", "500mg")
    rid, lines = _bill(cb, corr)
    key = container["devices"].pair(f"dev-{corr}", "phone", "Old phone", "Sunil")
    monkeypatch.setattr(access, "_LOCAL", {"127.0.0.1", "::1"})
    client.base_url = "https://testserver"
    return container, rid, lines, {"Authorization": f"Device {key}"}


def test_a_phone_that_cannot_read_sends_the_photo_and_this_pc_reads_it(client, monkeypatch):
    from rxpharma.contexts.mailbox.reading import RECEIVING
    container, rid, (dolo, _), auth = _phone(client, monkeypatch, "sc-photo")
    container["reader"] = reader = _PcReader(_strip(batch="DL650B07"))
    photo = {"scanId": "scan-photo-1", "receiptId": rid, "text": "", "readerVersion": "none",
             "photo": base64.b64encode(_JPEG).decode()}

    sent = client.post("/receiving/scans", headers=auth, json=photo)
    assert sent.status_code == 200, sent.text
    p = sent.json()["proposal"]
    assert (p["verdict"], p["lineId"], p["batchNo"]) == ("check", dolo, "DL650B07")
    assert [(data, priority) for data, priority, _ in reader.calls] == [(_JPEG, RECEIVING)]   # never ahead of a counter
    # the photo is the evidence a person checks; the reading is on record as the PC's
    assert client.get(f"/receiving/scans/scan-photo-1/crop?receiptId={rid}", headers=auth).content == _JPEG
    with container["db"].session() as s:
        event = [e for e in EventStore.stream(s, "receipt", rid) if e.type == "ScanProposed"][-1]
    assert event.device == "dev-sc-photo" and json.loads(event.payload)["readerVersion"] == "pc:none"

    again = client.post("/receiving/scans", headers=auth, json=photo)      # its answer was lost on the way
    assert again.json()["replayed"] is True and again.json()["proposal"]["batchNo"] == "DL650B07"
    assert len(reader.calls) == 1                                          # not read a second time
    client.post("/command", headers=auth, json={"name": "receiving.discardScan", "correlation": "sc-photo-disc",
                                                "payload": {"receiptId": rid, "scanId": "scan-photo-1", "reason": "twice"}})
    late = client.post("/receiving/scans", headers=auth, json=photo)
    assert late.json()["status"] == "discarded"                            # what became of it, for the phone


def test_a_photo_is_refused_plainly_when_no_pc_can_read_or_the_reader_is_busy(client, monkeypatch):
    from rxpharma.contexts.mailbox.reading import ReaderBusy, ReaderUnavailable
    container, rid, _, auth = _phone(client, monkeypatch, "sc-noread")
    photo = {"scanId": "scan-photo-2", "receiptId": rid, "text": "", "photo": base64.b64encode(_JPEG).decode()}

    container["reader"] = _PcReader(error=ReaderUnavailable("this PC has 2 GB of memory"))
    refused = client.post("/receiving/scans", headers=auth, json=photo)
    assert refused.status_code == 422 and refused.json()["code"] == "READER_UNAVAILABLE"
    assert "Pick or type the batch" in refused.json()["message"]

    container["reader"] = _PcReader(error=ReaderBusy("reading is paused while the counters are busy"))
    busy = client.post("/receiving/scans", headers=auth, json=photo)
    assert busy.status_code == 503                                          # the phone keeps it and tries later

    container["reader"] = _PcReader(_strip())
    assert client.post("/receiving/scans", headers=auth, json=photo).json()["proposal"]["verdict"] == "match"

    bad = client.post("/receiving/scans", headers=auth, json={**photo, "scanId": "scan-photo-3", "photo": "bm90IGEganBlZw=="})
    assert bad.status_code == 400
