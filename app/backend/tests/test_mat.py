"""The marker mat: finding the sheet in a photograph, cutting its slots from the full-
resolution image, and reading them against the bill being received."""
from __future__ import annotations

import urllib.parse

import cv2
import numpy as np
import pytest

from rxpharma.contexts.receiving import mat
from rxpharma.contracts.envelopes import Query

from test_device_pairing import _FakeLan, _pair, _remote, _start_pairing
from test_receiving_scans import _bill, _product, _strip


def _sheet_photo(layout_name="a4-6", filled=(), dpi=150, tilt=True, hide=(), size=(3200, 2300)) -> np.ndarray:
    """A photograph of the printed sheet on a desk, with a textured 'strip' in each filled slot."""
    layout = mat.LAYOUTS[layout_name]
    sheet = cv2.cvtColor(mat.render_mat(layout, dpi), cv2.COLOR_GRAY2BGR)
    px = dpi / 25.4
    rng = np.random.default_rng(7)
    for slot in filled:
        x0, y0, x1, y1 = (int(v * px) for v in mat.slot_rect_mm(layout, slot))
        patch = rng.integers(90, 200, (y1 - y0 - 40, x1 - x0 - 40, 1), dtype=np.uint8).repeat(3, axis=2)
        sheet[y0 + 20:y1 - 20, x0 + 20:x1 - 20] = patch
    for marker_id in hide:
        corners = mat.marker_corners_mm(layout)[marker_id]
        x0, y0 = (int(v * px) for v in corners.min(axis=0))
        x1, y1 = (int(v * px) for v in corners.max(axis=0))
        sheet[y0 - 4:y1 + 4, x0 - 4:x1 + 4] = 255
    if not tilt:
        return sheet
    h, w = sheet.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[300, 250], [size[0] - 400, 150], [size[0] - 300, size[1] - 300], [250, size[1] - 200]])
    return cv2.warpPerspective(sheet, cv2.getPerspectiveTransform(src, dst), size, borderValue=(90, 100, 110))


def _jpeg(image: np.ndarray) -> bytes:
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


# -- the sheet ------------------------------------------------------------------------------

def test_the_sheets_are_true_scale_and_slots_do_not_touch_the_markers():
    for layout in mat.LAYOUTS.values():
        assert mat.render_mat(layout, 100).shape == (round(layout.height_mm * 100 / 25.4),
                                                      round(layout.width_mm * 100 / 25.4))
        corners = np.concatenate(list(mat.marker_corners_mm(layout).values()))
        for slot in range(1, layout.slots + 1):
            x0, y0, x1, y1 = mat.slot_rect_mm(layout, slot)
            inside = (corners[:, 0] > x0) & (corners[:, 0] < x1) & (corners[:, 1] > y0) & (corners[:, 1] < y1)
            assert not inside.any()
    a4 = mat.LAYOUTS["a4-6"]
    assert mat.slot_rect_mm(a4, 1)[:2] == (10.0, 34.0) and a4.slots == 6
    assert mat.LAYOUTS["a3-20"].slots == 20
    with pytest.raises(ValueError):
        mat.slot_rect_mm(a4, 7)


def test_the_printable_files_are_pdf_and_png():
    assert mat.mat_file(mat.LAYOUTS["a4-6"], "pdf").startswith(b"%PDF")
    assert mat.mat_file(mat.LAYOUTS["a4-6"], "png", dpi=100).startswith(b"\x89PNG")


def test_the_sheet_is_found_straightened_and_its_slots_cut_from_the_photo():
    photo = _sheet_photo(filled=(2, 5))
    rect = mat.rectify(photo, "a4-6")
    assert rect.layout.name == "a4-6" and rect.found == [0, 1, 2, 3]
    assert rect.error_mm < 0.5 and 7 < rect.seen_px_per_mm < 10
    crops = {n: mat.slot_crop(photo, rect, n) for n in range(1, 7)}
    assert [n for n, c in crops.items() if c.occupied] == [2, 5]
    height, width = crops[1].image.shape[:2]
    assert abs(width / height - (138.5 - 6) / (47.3 - 6)) < 0.05              # straightened to the true shape


def test_the_layout_is_known_from_its_markers():
    rect = mat.rectify(_sheet_photo("a3-20", filled=(1, 20), dpi=100, size=(3600, 2600)))
    assert rect.layout.name == "a3-20" and rect.layout.slots == 20
    with pytest.raises(mat.MatNotFound):
        mat.rectify(_sheet_photo("a3-20", dpi=100, size=(3600, 2600)), "a4-6")


def test_three_markers_are_enough_with_a_warning_two_are_not():
    rect = mat.rectify(_sheet_photo(hide=(2,)))
    assert rect.found == [0, 1, 3] and any("3 of 4" in w for w in rect.warnings)
    with pytest.raises(mat.MatNotFound) as err:
        mat.rectify(_sheet_photo(hide=(2, 3)))
    assert "2 of 4" in str(err.value) and err.value.found == [0, 1]
    with pytest.raises(mat.MatNotFound):
        mat.rectify(np.full((800, 1200, 3), 200, dtype=np.uint8))


def test_a_photo_taken_from_too_far_says_how_tall_the_text_is():
    far = _sheet_photo(dpi=100, size=(1700, 1300))
    far = cv2.resize(far, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA)
    rect = mat.rectify(far)
    assert rect.text_px < mat.TEXT_PX_FLOOR and any("Too far" in w for w in rect.warnings)


# -- reading it against a bill --------------------------------------------------------------------

class _Reader:
    """Reads the slots in the order they are asked for, as the real reader would be asked."""

    def __init__(self, texts):
        self.texts = list(texts)
        self.calls = 0

    def read_image(self, data, **options):  # noqa: ANN001, ARG002
        assert data.startswith(b"\xff\xd8") and options["priority"] == 2          # MAT priority, a JPEG crop
        text = self.texts[self.calls]
        self.calls += 1
        return type("Run", (), {"read": type("Read", (), {"text": text})()})()


@pytest.fixture
def desk(client, monkeypatch):
    """A receiving PC with a bill of two lines, and a paired phone."""
    client.app.state.lan = _FakeLan()
    codes = {kind: _start_pairing(client, kind)["code"] for kind in ("pc", "phone")}
    container = client.app.state.container
    cb = container["command_bus"]
    _product(cb, "prod-dolo", "Dolo 650", "650mg")
    _product(cb, "prod-azi", "Azithral 500", "500mg")
    rid, lines = _bill(cb)
    remote = _remote(client, monkeypatch)
    remote.pc = {"Authorization": "Device " + _pair(remote, codes["pc"], name="PC").json()["key"]}
    remote.phone = {"Authorization": "Device " + _pair(remote, codes["phone"]).json()["key"]}
    remote.put("/station/main/state", json={"mode": "receiving", "receiptId": rid}, headers=remote.pc)
    remote.rid, remote.lines, remote.container = rid, lines, container
    return remote


def _upload(desk, photo, mat_id="mat-test-1", query="", meta=None, wait=1):
    headers = dict(desk.phone, **{"Content-Type": "image/jpeg"})
    if meta is not None:
        import json
        headers["X-Capture-Meta"] = urllib.parse.quote(json.dumps(meta))
    return desk.post(f"/station/scan-mat?matId={mat_id}&layout=a4-6&wait={wait}{query}", content=_jpeg(photo),
                     headers=headers)


def test_a_photographed_mat_becomes_scans_on_the_bill_one_per_strip(desk):
    desk.container["mats"]._reader = _Reader([_strip(), _strip(brand="AZITHRAL 500", batch="AZ5001", exp="12/2027",
                                                                mrp="119.50")])
    r = _upload(desk, _sheet_photo(filled=(1, 4)))
    assert r.status_code == 200, r.text
    started = r.json()
    assert started["state"] == "done" and started["found"] == [0, 1, 2, 3] and started["slots"] == 6

    view = desk.get("/station/mat/mat-test-1", headers=desk.phone).json()
    by_slot = {s["slot"]: s for s in view["slots"]}
    assert view["state"] == "done" and view["receiptId"] == desk.rid and len(by_slot) == 6
    assert (by_slot[1]["verdict"], by_slot[1]["lineId"]) == ("match", desk.lines[0])
    assert (by_slot[4]["verdict"], by_slot[4]["lineId"]) == ("match", desk.lines[1])
    assert [by_slot[n]["state"] for n in (2, 3, 5, 6)] == ["empty"] * 4
    assert view["summary"] == {"total": 6, "read": 2, "matched": 2, "check": 0, "unmatched": 0, "empty": 4,
                               "unreadable": 0}
    assert by_slot[1]["status"] == "proposed"                              # nothing is accepted by itself

    scans = desk.container["query_bus"].dispatch(Query(name="receiving.getReceipt", params={"id": desk.rid})).data["scans"]
    assert sorted(s["scanId"] for s in scans) == ["mat-mat-test-1-1-1", "mat-mat-test-1-4-1"]

    got = desk.get("/station/main/results", headers=desk.pc).json()["results"]
    assert sorted(r["payload"]["slot"] for r in got) == [1, 2, 3, 4, 5, 6] or len(got) >= 2
    assert {r["kind"] for r in got} == {"slot"}
    crop = desk.get("/station/mat/mat-test-1/slots/1.jpg", headers=desk.phone)
    assert crop.status_code == 200 and crop.content.startswith(b"\xff\xd8")


def test_a_strip_that_differs_from_the_bill_is_a_check_and_keeps_its_picture(desk, tmp_path):
    desk.container["mats"]._reader = _Reader([_strip(batch="DL650B07")])
    _upload(desk, _sheet_photo(filled=(3,)))
    slot = {s["slot"]: s for s in desk.get("/station/mat/mat-test-1", headers=desk.phone).json()["slots"]}[3]
    assert slot["verdict"] == "check" and "batch_differs" in slot["flags"]
    kept = desk.get(f"/receiving/scans/{slot['scanId']}/crop?receiptId={desk.rid}", headers=desk.phone)
    assert kept.status_code == 200                                         # the evidence a person looks at


def test_two_strips_for_one_line_are_noted_not_refused(desk):
    desk.container["mats"]._reader = _Reader([_strip(), _strip()])
    _upload(desk, _sheet_photo(filled=(1, 2)))
    slots = {s["slot"]: s for s in desk.get("/station/mat/mat-test-1", headers=desk.phone).json()["slots"]}
    assert slots[1]["duplicateOf"] is None and slots[2]["duplicateOf"] == 1


def test_rescanning_one_slot_replaces_only_that_slot(desk):
    reader = _Reader([_strip(), _strip(brand="AZITHRAL 500", batch="AZ5001", exp="12/2027"), _strip(batch="DL650B07")])
    desk.container["mats"]._reader = reader
    photo = _sheet_photo(filled=(1, 4))
    _upload(desk, photo)
    desk.container["mats"]._reader = _Reader(["DOLO 650\nB.No. DL650A12\nEXP. 04/2028"])
    again = _upload(desk, photo, query="&only=1")
    assert again.status_code == 200
    view = desk.get("/station/mat/mat-test-1", headers=desk.phone).json()
    slots = {s["slot"]: s for s in view["slots"]}
    assert (slots[1]["attempt"], slots[4]["attempt"]) == (2, 1)
    assert slots[1]["scanId"] == "mat-mat-test-1-1-2"
    scans = {s["scanId"]: s["status"] for s in desk.container["query_bus"].dispatch(
        Query(name="receiving.getReceipt", params={"id": desk.rid})).data["scans"]}
    assert scans["mat-mat-test-1-1-1"] == "discarded" and scans["mat-mat-test-1-1-2"] == "proposed"
    assert scans["mat-mat-test-1-4-1"] == "proposed"                         # the other strip is untouched


def test_missing_markers_are_refused_with_what_was_seen(desk):
    r = _upload(desk, _sheet_photo(filled=(1,), hide=(0, 2)))
    assert r.status_code == 422 and r.json()["code"] == "MAT_MARKERS" and r.json()["found"] == [1, 3]


def test_a_pc_that_cannot_read_says_so_for_every_strip(desk):
    from rxpharma.contexts.mailbox.reading import NoReader
    desk.container["mats"]._reader = NoReader("this PC has too little memory")
    _upload(desk, _sheet_photo(filled=(1, 2)))
    view = desk.get("/station/mat/mat-test-1", headers=desk.phone).json()
    assert view["summary"]["unreadable"] == 2 and "cannot read" in view["slots"][0]["reason"]


def test_a_crash_while_reading_does_not_leave_the_mat_reading_for_ever(desk):
    class Broken:
        def read_image(self, data, **options):  # noqa: ANN001, ARG002
            raise RuntimeError("boom")

    desk.container["mats"]._reader = Broken()
    r = _upload(desk, _sheet_photo(filled=(1, 2)))
    assert r.status_code == 200
    view = desk.get("/station/mat/mat-test-1", headers=desk.phone).json()
    assert view["state"] == "done" and view["summary"]["unreadable"] == 6          # nothing is left "pending"
    assert "reading failed" in view["slots"][0]["reason"]


def test_mat_scanning_needs_a_receiving_screen(desk):
    desk.put("/station/main/state", json={"mode": "counter"}, headers=desk.pc)
    r = _upload(desk, _sheet_photo(filled=(1,)))
    assert r.status_code == 409 and r.json()["code"] == "STATION_NOT_RECEIVING"
    desk.put("/station/main/state", json={"mode": "idle"}, headers=desk.pc)
    assert _upload(desk, _sheet_photo(filled=(1,))).json()["code"] == "STATION_IDLE"


def test_a_mat_belongs_to_its_station_and_asking_about_another_is_a_404(desk):
    assert desk.get("/station/mat/no-such-mat", headers=desk.phone).status_code == 404
    assert desk.get("/station/mat/..%2Fetc", headers=desk.phone).status_code in (404, 422)
    assert desk.get("/station/mat/mat-test-1/slots/x.jpg", headers=desk.phone).status_code == 404


def test_the_mat_can_be_printed_from_the_api(desk):
    layouts = desk.get("/station/mat-layouts", headers=desk.phone).json()
    assert [(l["name"], l["slots"]) for l in layouts] == [("a4-6", 6), ("a3-20", 20)]
    pdf = desk.get("/station/mat-layouts/a4-6.pdf", headers=desk.phone)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"
    assert desk.get("/station/mat-layouts/a9.pdf", headers=desk.phone).status_code == 404


def test_a_trial_mat_logs_every_strip_with_how_it_was_taken(desk):
    desk.container["mats"]._reader = _Reader([_strip(), _strip(brand="AZITHRAL 500", batch="AZ5001", exp="12/2027")])
    meta = {"trial": True, "deviceModel": "Pixel 7", "strategy": "B", "torch": "polariser", "lighting": "tube",
            "profile": "pixel7-back", "stripsPerPhoto": 6, "exposureTimeNs": 8_000_000, "iso": 200,
            "sharpness": 412.5, "glare": 0.012, "burst": 3, "burstPick": 1}
    _upload(desk, _sheet_photo(filled=(1, 4)), meta=meta)
    rows = desk.container["strip_trials"].trials(10)
    assert len(rows) == 2
    one = next(r for r in rows if r["slot"] == 1)
    assert (one["source"], one["deviceModel"], one["strategy"], one["torch"], one["lighting"]) == (
        "mat", "Pixel 7", "B", "polariser", "tube")
    assert (one["stripsPerPhoto"], one["attempt"], one["reader"], one["glare"]) == (6, 1, "pc", 0.012)
    assert one["verdict"] == "match" and one["captureWidth"] == 3200
    desk.container["mats"]._reader = _Reader([_strip()])
    _upload(desk, _sheet_photo(filled=(1,)), mat_id="mat-test-2", meta={"deviceModel": "Pixel 7"})
    assert len(desk.container["strip_trials"].trials(10)) == 2             # not trial mode: nothing logged
