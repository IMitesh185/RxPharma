"""Voice outcomes and the replay harness: the measurements the voice rollout is judged on (tasks 6.1, 12.1, 12.2)."""
from __future__ import annotations

import io

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.tools import voice_replay


def _record(cb, tag, outcome, heard="dolo 650", lang="hi-IN", ms=1500, **extra):  # noqa: ANN001
    return cb.dispatch(Command(name="voice.recordOutcome", correlation=f"vc-{tag}", payload={
        "utteranceId": f"utt-{tag}-0001", "heard": heard, "lang": lang, "outcome": outcome, "ms": ms, **extra}))


def _metrics(qb, **params):  # noqa: ANN001
    return qb.dispatch(Query(name="voice.getMetrics", params=params)).data


def test_no_spoken_requests_yet_gives_no_rates(container):
    m = _metrics(container["query_bus"])
    assert m["total"] == 0 and m["correctionRate"] is None and m["medianMsToAdd"] is None


def test_the_correction_rate_the_time_per_line_and_the_words_corrected(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _record(cb, "a", "added", ms=1000)
    _record(cb, "b", "added", ms=3000)
    _record(cb, "c", "cancelled", heard="dolo 6 50", ms=900)
    _record(cb, "d", "chose_other", heard="dolo 6 50", lang="mr-IN")
    _record(cb, "e", "not_found", heard="xyz", lang="mr-IN")
    m = _metrics(qb)
    assert (m["total"], m["added"], m["corrections"], m["notFound"]) == (5, 2, 2, 1)
    assert m["correctionRate"] == 0.4 and m["notFoundRate"] == 0.2
    assert m["medianMsToAdd"] == 2000
    assert m["byLanguage"]["mr-IN"]["total"] == 2 and m["byLanguage"]["hi-IN"]["total"] == 3
    assert m["mostCorrected"] == [{"heard": "dolo 6 50", "times": 2}]


def test_a_resent_outcome_counts_once_and_bad_ones_are_refused(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _record(cb, "r", "added")
    again = _record(cb, "r", "added")
    assert again.replayed and _metrics(qb)["total"] == 1
    with pytest.raises(Exception):
        _record(cb, "s", "sold_it")


def test_the_figures_come_back_after_the_read_model_is_rebuilt(container):
    cb, qb = container["command_bus"], container["query_bus"]
    _record(cb, "t", "cancelled")
    assert _metrics(qb)["corrections"] == 1
    projector = next(p for p in container["projections"].projectors if p.name == "vc_outcomes")
    with container["db"].begin() as s:
        container["projections"].rebuild(s, projector)
    assert _metrics(qb)["corrections"] == 1


CORPUS = """id,engine,lang,heard,product,qty,unit
1,phone,hi-IN,dolo 650 do strip,Dolo 650,2,strip
2,phone,hi-IN,डोलो 650 दो पट्टी,Dolo 650,2,strip
3,phone,mr-IN,dolo 650 teen patta,Dolo 650,3,strip
4,pc,hi-IN,dolo 650 do strip,Dolo 650,2,strip
5,pc,hi-IN,dollo sixty fifty two strip,Dolo 650,2,strip
6,pc,mr-IN,gibberish words here,-,,
7,phone,hi-IN,paracetamol 650,Dolo 650,,
"""


def test_the_replay_harness_scores_each_engine_on_what_it_would_have_done(seeded):
    rows = voice_replay.read_corpus(io.StringIO(CORPUS))
    report = voice_replay.replay(seeded, rows)
    assert report["total"] == 7
    phone, pc = report["byEngine"]["phone"], report["byEngine"]["pc"]
    assert phone["total"] == 4 and pc["total"] == 3
    assert phone["exact"] >= 2 and phone["wrongCommitted"] == 0
    # nothing recognised at all is a miss, never a wrong medicine
    gibberish = [r for r in report["rows"] if r["id"] == "6"][0]
    assert gibberish["result"] == "correct_miss"
    # a molecule is a choice, not a guess: the expected medicine is offered but nothing is added by itself
    molecule = [r for r in report["rows"] if r["id"] == "7"][0]
    assert molecule["result"] in ("asked", "exact")


def test_a_wrong_medicine_that_would_have_been_added_by_itself_is_counted_as_the_dangerous_miss(seeded):
    rows = voice_replay.read_corpus(io.StringIO("id,engine,lang,heard,product,qty,unit\n1,phone,en-IN,dolo 650 two strips,Azithral 500,2,strip\n"))
    report = voice_replay.replay(seeded, rows)
    assert report["byEngine"]["phone"]["wrongCommitted"] == 1
    assert report["wrongCommittedRate"] == 1.0


def test_the_report_prints_a_table_a_person_can_read(seeded):
    rows = voice_replay.read_corpus(io.StringIO(CORPUS))
    text = voice_replay.format_report(voice_replay.replay(seeded, rows))
    assert "engine" in text and "phone" in text and "pc" in text and "wrong" in text.lower()
