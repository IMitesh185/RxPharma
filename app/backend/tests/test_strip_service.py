from __future__ import annotations

from types import SimpleNamespace

import pytest

from rxpharma.contexts.mailbox import ocr
from rxpharma.contexts.receiving.reader import StripReadService


class Queries:
    def __init__(self, verified=True):
        self.verified = verified

    def dispatch(self, query):
        if query.name == "inventory.identifyFromText":
            return SimpleNamespace(data={"productId": "dolo", "brand": "Dolo 650", "score": 1,
                                         "confident": self.verified, "candidates": []})
        assert query.name == "inventory.getProductBatches"
        return SimpleNamespace(data=[{"batchId": "known", "batchNo": "AB1234", "exp": "2028-04-30",
                                      "mrp": 3050, "qty": 20}])


@pytest.mark.parametrize("text,verdict", [
    ("Dolo 650 B.NO. ZZ9999 EXP 04/28", "unmatched"),
    ("Dolo 650", "unmatched"),
    ("Dolo 650 B.NO. AB1234", "check"),
    ("Dolo 650 B.NO. AB1235 EXP 04/28", "check"),
    ("Dolo 650 B.NO. AB1234 EXP 03/28", "check"),
    ("Dolo 650 B.NO. AB1234 EXP 04/28", "confident"),
])
def test_service_keeps_single_batch_uncertainty(monkeypatch, text, verdict):
    monkeypatch.setattr(ocr, "ocr_image", lambda *args, **kwargs: ocr.OcrRun(read=ocr.OcrRead(text=text)))
    result = StripReadService(Queries()).read(b"image")
    assert result["verdict"] == verdict
    assert result["read"]["batch"] in text
    assert result["batchOptions"][0]["exp"] == "2028-04-30"


def test_ocr_does_not_stop_on_a_brand_or_partial_overprint(monkeypatch):
    def read_image(data, **options):
        for check in (options["accept"], options["enough"]):
            assert not check("Dolo 650")
            assert not check("Dolo 650 B.NO. AB1234")
            assert not check("Dolo 650 B.NO. AB1235 EXP 04/28")
            assert check("Dolo 650 B.NO. AB1234 EXP 04/28")
        assert options["limit"] == 4
        return ocr.OcrRun(read=ocr.OcrRead(text="Dolo 650 B.NO. AB1234 EXP 04/28"))
    monkeypatch.setattr(ocr, "ocr_image", read_image)
    assert StripReadService(Queries()).read(b"image")["verdict"] == "confident"


def test_exact_batch_without_verified_medicine_requires_review(monkeypatch):
    monkeypatch.setattr(ocr, "ocr_image", lambda *args, **kwargs: ocr.OcrRun(
        read=ocr.OcrRead(text="B.NO. AB1234 EXP 04/28"),
    ))
    result = StripReadService(Queries(verified=False)).read(b"image", med_id="dolo")
    assert result["verdict"] == "check"
    assert not result["medVerified"]