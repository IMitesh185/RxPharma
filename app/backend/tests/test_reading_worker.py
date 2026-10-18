"""The reading worker: photos and scanned bills are read in a process of their own,
one at a time, the most urgent first, and never at the counter's expense."""
from __future__ import annotations

import io
import json
import os
import threading
import time

import pytest

from rxpharma.contexts.mailbox.reading import (
    BILL, COUNTER, MAT, RECEIVING, NoReader, ReaderBusy, ReaderUnavailable, WorkerReader, make_reader,
)
from rxpharma.kernel.metrics import LatencyTracker

_FAKE = {"RXPHARMA_READER_FAKE": "1"}


def _script(**script) -> bytes:
    return json.dumps(script).encode("utf-8")


@pytest.fixture
def workers():
    made: list[WorkerReader] = []

    def make(**kwargs) -> WorkerReader:
        kwargs.setdefault("child_env", _FAKE)
        kwargs.setdefault("poll_s", 0.05)
        reader = WorkerReader(**kwargs)
        made.append(reader)
        return reader

    yield make
    for reader in made:
        reader.close()


def _in_thread(fn, results: list, label: str) -> threading.Thread:  # noqa: ANN001
    def run() -> None:
        try:
            fn()
            results.append(label)
        except Exception as exc:  # noqa: BLE001
            results.append(f"{label}:{type(exc).__name__}")
    t = threading.Thread(target=run)
    t.start()
    return t


def _wait_until(check, seconds: float = 10.0) -> None:  # noqa: ANN001
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, "timed out waiting"
        time.sleep(0.02)


def test_a_read_runs_in_its_own_process_and_asks_back_when_good_enough(workers):
    reader = workers()
    asked: list[str] = []

    def accept(text: str) -> bool:
        asked.append(text)
        return "EXP" in text

    run = reader.read_image(_script(texts=["upside down", "DOLO 650 B.NO. AB1234 EXP 04/28", "never read"]),
                            accept=accept, priority=RECEIVING)
    assert run.read.text == "DOLO 650 B.NO. AB1234 EXP 04/28" and run.rotations == 2
    assert asked == ["upside down", "DOLO 650 B.NO. AB1234 EXP 04/28"]     # stopped as soon as it was good
    status = reader.status()
    assert status["running"] and status["pid"] != os.getpid() and status["reads"] == 1


def test_the_most_urgent_read_goes_first(workers):
    reader = workers()
    reader.read_image(_script(texts=["warm"]))                     # worker up before timing anything
    done: list[str] = []
    threads = [_in_thread(lambda: reader.read_image(_script(sleep=0.8), priority=RECEIVING), done, "receiving")]
    _wait_until(lambda: reader.status()["reading"] == "receiving")
    for label, priority in (("bill", BILL), ("mat", MAT), ("counter", COUNTER)):
        threads.append(_in_thread(lambda p=priority: reader.read_image(_script(texts=["x"]), priority=p), done, label))
    _wait_until(lambda: reader.status()["waiting"] == 3)
    for t in threads:
        t.join(20)
    assert done == ["receiving", "counter", "mat", "bill"]


def test_a_scanned_bill_waits_while_someone_is_billing(workers):
    now = [1000.0]
    latency = LatencyTracker(clock=lambda: now[0])
    reader = workers(latency=latency)
    latency.mark_counter_activity()
    done: list[str] = []
    t = _in_thread(lambda: reader.read_pdf("bill.pdf", priority=BILL), done, "bill")
    time.sleep(0.5)
    assert done == [] and reader.status()["waiting"] == 1          # still waiting for the counter
    reader.read_image(_script(texts=["counter"]), priority=COUNTER)   # the counter itself is not held up
    now[0] += 60                                                       # the counter went quiet
    t.join(10)
    assert done == ["bill"]


def test_a_worker_that_stops_is_started_again_for_the_next_read(workers):
    reader = workers()
    first = reader.read_image(_script(texts=["a"]))
    pid = reader.status()["pid"]
    with pytest.raises(ReaderBusy):
        reader.read_image(_script(crash=True))
    again = reader.read_image(_script(texts=["b"]))
    assert (first.read.text, again.read.text) == ("a", "b")
    assert reader.status()["pid"] != pid


def test_a_read_that_takes_too_long_is_stopped(workers):
    reader = workers(timeouts={RECEIVING: 0.5})
    started = time.monotonic()
    with pytest.raises(ReaderBusy, match="too long"):
        reader.read_image(_script(sleep=5), priority=RECEIVING)
    assert time.monotonic() - started < 4
    assert reader.read_image(_script(texts=["next"])).read.text == "next"


def test_short_of_memory_a_counter_read_is_refused_at_once_and_others_wait(workers):
    free = [100.0]
    reader = workers(memory=lambda: (8192.0, free[0]), min_free_mb=700)
    started = time.monotonic()
    with pytest.raises(ReaderBusy, match="free memory"):
        reader.read_image(_script(texts=["x"]), priority=COUNTER)
    assert time.monotonic() - started < 2
    done: list[str] = []
    t = _in_thread(lambda: reader.read_image(_script(texts=["y"]), priority=RECEIVING), done, "receiving")
    time.sleep(0.5)
    assert done == []
    free[0] = 4000.0
    t.join(15)
    assert done == ["receiving"]


def test_a_pc_without_enough_memory_does_not_read(monkeypatch):
    from rxpharma.contexts.mailbox import reading
    monkeypatch.setattr(reading, "memory_mb", lambda: (2000.0, 900.0))
    reader = make_reader("auto")
    assert isinstance(reader, NoReader) and "phones read for it" in reader.reason
    with pytest.raises(ReaderUnavailable):
        reader.read_image(b"photo", priority=COUNTER)
    assert reader.read_pdf("bill.pdf").text == ""                  # a scanned bill is left for a person
    forced = make_reader("worker")
    try:
        assert isinstance(forced, WorkerReader)
    finally:
        forced.close()


def test_the_counter_is_told_to_use_a_phone_when_this_pc_does_not_read(monkeypatch, db_url):
    from fastapi.testclient import TestClient
    from rxpharma.api import create_app
    monkeypatch.setenv("RXPHARMA_READER", "off")
    client = TestClient(create_app(db_url))
    r = client.post("/strip/read", content=b"\xff\xd8 photo")
    assert r.status_code == 503 and "Scan with a phone" in r.json()["reason"]
    assert client.post("/query", json={"name": "system.getReader", "params": {}}).json()["data"]["available"] is False


def test_a_scanned_bill_is_left_for_a_person_when_this_pc_does_not_read(tmp_path):
    from PIL import Image
    from rxpharma.contexts.mailbox.parser import FileBillParser
    pdf = tmp_path / "scanned.pdf"
    Image.new("RGB", (400, 300), "white").save(pdf, "PDF")
    assert FileBillParser(NoReader("switched off")).parse(str(pdf), "pdf").status == "needs_ocr"


def _strip_photo() -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (2000, 800), (205, 208, 212))
    d = ImageDraw.Draw(img)
    d.text((60, 40), "DOLO-650", fill=(20, 40, 120), font=ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 150))
    small = ImageFont.truetype(r"C:\Windows\Fonts\consola.ttf", 40)
    d.text((60, 300), "B.No. DL650A12   MFG. 05/2026", fill=(25, 25, 25), font=small)
    d.text((60, 380), "EXP. 04/2028   M.R.P. Rs.33.60", fill=(25, 25, 25), font=small)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


@pytest.mark.skipif(not os.path.exists(r"C:\Windows\Fonts\consola.ttf"), reason="needs Windows fonts")
def test_the_real_reader_reads_a_strip_in_its_own_process(workers):
    reader = workers(child_env={"RXPHARMA_READER_FAKE": "0"})
    reader.start()
    run = reader.read_image(_strip_photo(), priority=COUNTER, accept=lambda text: "EXP" in text, max_side=2000)
    assert "DL650A12" in run.read.text and "04/2028" in run.read.text
    assert run.width == 2000 and reader.status()["pid"] != os.getpid()
