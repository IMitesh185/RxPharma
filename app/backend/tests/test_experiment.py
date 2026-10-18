"""Trial logging of how each strip was captured, and the report that compares ways of
capturing against the bar a scanner has to clear before it replaces the camera."""
from __future__ import annotations

import pytest

from rxpharma.contexts.receiving.trials import StripTrialService, clean_meta


@pytest.fixture
def trials(container):
    return StripTrialService(container["db"], container["query_bus"])


def _log(trials, *, source="mat", verdict="match", torch="off", strips=6, attempt=1, correct=True, judged=True,
         model="Pixel 7", strategy="B", lighting="tube", ms=2000):
    row = trials.log_station(
        source=source, text="B.NO. DL650A12 EXP 04/28", verdict=verdict, total_ms=ms,
        meta={"deviceModel": model, "strategy": strategy, "torch": torch, "stripsPerPhoto": strips,
              "attempt": attempt, "lighting": lighting, "width": 4000, "height": 3000})
    if judged:
        trials.judge(row["trialId"], correct, "" if correct else "glare")
    return row


def test_capture_details_are_made_safe_before_they_are_kept():
    meta = clean_meta({"deviceModel": "x" * 500, "strategy": "Z", "torch": "laser", "lighting": "moon",
                       "iso": "abc", "glare": 7, "stripsPerPhoto": -3, "slot": "4", "evil": "drop table",
                       "exposureCompensation": -9999, "trial": 1}, source="counter")
    assert len(meta["deviceModel"]) == 60 and meta["strategy"] == "" and meta["torch"] == "" and meta["lighting"] == ""
    assert (meta["iso"], meta["glare"], meta["stripsPerPhoto"], meta["slot"]) == (0, 1.0, 1, 4)
    assert meta["exposureCompensation"] == -100 and meta["source"] == "counter" and meta["trial"] is True
    assert "evil" not in meta


def test_a_logged_strip_comes_back_with_how_it_was_taken(trials):
    row = _log(trials, torch="polariser", judged=False)
    (back,) = trials.trials(10)
    assert back["trialId"] == row["trialId"]
    assert (back["source"], back["torch"], back["strategy"], back["stripsPerPhoto"], back["lighting"]) == (
        "mat", "polariser", "B", 6, "tube")
    assert back["batch"] == "DL650A12" and back["exp"] == "04/28" and back["judged"] is False
    assert trials.trials(10, unjudged=True)[0]["trialId"] == row["trialId"]
    trials.judge(row["trialId"], True)
    assert trials.trials(10, unjudged=True) == []
    assert trials.trials(10)[0]["deviceModel"] == "Pixel 7"                 # judging keeps the capture details


def test_a_way_of_capturing_passes_only_with_enough_judged_strips_and_none_wrong_unseen(trials):
    for _ in range(100):
        _log(trials, torch="polariser")
    report = {(g["torch"]): g for g in trials.experiment()["groups"]}
    good = report["polariser"]
    assert (good["strips"], good["judged"], good["rightBatch"], good["silentWrong"], good["gate"]) == (
        100, 100, 1.0, 0, "pass")
    assert good["stripsPerPhoto"] == 6 and good["medianMs"] == 2000

    # one strip wrong with nobody looking sinks it, however good the rest
    _log(trials, torch="polariser", correct=False)
    sunk = {(g["torch"]): g for g in trials.experiment()["groups"]}["polariser"]
    assert sunk["silentWrong"] == 1 and sunk["gate"] == "fail"


def test_the_bar_covers_accuracy_and_second_aims(trials):
    for i in range(100):
        _log(trials, torch="on", verdict="check", attempt=2 if i < 11 else 1)        # 11% needed a second aim
    assert {g["torch"]: g for g in trials.experiment()["groups"]}["on"]["gate"] == "fail"

    for i in range(100):
        _log(trials, torch="off", verdict="check", correct=i >= 3)                      # 97% right, all seen by a person
    off = {g["torch"]: g for g in trials.experiment()["groups"]}["off"]
    assert off["rightBatch"] == 0.97 and off["silentWrong"] == 0 and off["gate"] == "fail"


def test_a_few_strips_are_not_enough_to_say(trials):
    for _ in range(5):
        _log(trials, torch="polariser")
    group = trials.experiment()["groups"][0]
    assert group["gate"] == "not enough judged strips" and group["enoughData"] is False
    assert trials.experiment(min_judged=5)["groups"][0]["gate"] == "pass"


def test_ways_of_capturing_are_kept_apart(trials):
    _log(trials, source="mat", strips=6)
    _log(trials, source="mat", strips=20)
    _log(trials, source="pc-webcam", model="", strategy="", torch="", strips=1, lighting="")
    keys = {(g["source"], g["stripsPerPhoto"]) for g in trials.experiment(min_judged=1)["groups"]}
    assert keys == {("mat", 6), ("mat", 20), ("pc-webcam", 1)}


def test_the_experiment_report_is_served(client, trials):
    _log(trials)
    body = client.get("/strip/experiment?minJudged=1").json()
    assert body["bar"] == {"rightBatch": 0.99, "silentWrong": 0, "secondAim": 0.10}
    assert client.get("/strip/trials?unjudged=true").status_code == 200


def test_the_report_and_the_mat_can_be_made_from_the_command_line(db_url, monkeypatch, tmp_path, capsys):
    from rxpharma.kernel.db import Database
    from rxpharma.tools import experiment_report, print_mat

    monkeypatch.setenv("RXPHARMA_DB", db_url)
    assert experiment_report.main([]) == 1                                     # nothing yet: says what to do
    assert "capture page" in capsys.readouterr().out
    db = Database(db_url)
    db.create_all()
    local = StripTrialService(db, None)
    for _ in range(3):
        row = local.log_station(source="mat", text="B.NO. A1 EXP 04/28", verdict="check", meta={"torch": "off"})
        local.judge(row["trialId"], True)
    out = tmp_path / "report.csv"
    assert experiment_report.main(["--min-judged", "3", "--csv", str(out)]) == 0
    shown = capsys.readouterr().out
    assert "mat" in shown and "pass" in shown and "gate" in shown
    assert out.read_text().splitlines()[0].startswith("source,deviceModel")

    pdf = tmp_path / "mat.pdf"
    assert print_mat.main(["a4-6", str(pdf), "--dpi", "100"]) == 0
    assert pdf.read_bytes().startswith(b"%PDF")
