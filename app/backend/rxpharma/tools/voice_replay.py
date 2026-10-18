"""Replay recorded spoken requests through the real interpreter and score each speech engine.

This is how the engine for voice is chosen (task 6.1) and how voice is judged before and during the
rollout (12.1, 12.2). Say a list of real counter requests into each candidate engine (the phone's
keyboard microphone, Windows voice typing, ...), save what each one wrote, note what the pharmacist
meant, and run this. Nothing here listens; it reads text.

The corpus is a CSV, one spoken request per row:

    id,engine,lang,heard,product,qty,unit
    1,phone,hi-IN,dolo 650 do strip,Dolo 650,2,strip
    2,pc,mr-IN,gibberish,-,,

``product`` is what was meant (a brand, or a product id), or ``-`` when nothing in stock should match.
``qty`` and ``unit`` are optional. Each request is scored by what the counter would have done:

* ``exact``            the right medicine and quantity, and it would have gone on by itself
* ``asked``            the right medicine was offered as a choice, or named but not in stock
* ``missed``           the right medicine was not found (the pharmacist types it instead; no harm done)
* ``correct_miss``     nothing should match and nothing did
* ``wrong_committed``  the wrong medicine or quantity would have gone on by itself  <- the one to keep near zero

Run from app/backend:

    .venv\\Scripts\\python.exe -m rxpharma.tools.voice_replay corpus.csv [--db sqlite:///rxpharma.db]
"""
from __future__ import annotations

import argparse
import csv
import sys
from typing import IO

from ..contracts.envelopes import Query

RESULTS = ("exact", "asked", "missed", "correct_miss", "wrong_committed")


def read_corpus(source: IO[str]) -> list[dict]:
    rows = []
    for number, row in enumerate(csv.DictReader(source), start=2):
        if not (row.get("heard") or "").strip():
            raise ValueError(f"line {number}: 'heard' is empty")
        rows.append({k: (v or "").strip() for k, v in row.items() if k})
    return rows


def _is(candidate: dict, expected: str) -> bool:
    wanted = expected.lower()
    return wanted in (candidate["productId"].lower(), candidate["brand"].lower()) or wanted in candidate["brand"].lower()


def _score(row: dict, got: dict) -> str:
    expected = row.get("product", "")
    nothing_expected = expected in ("", "-")
    cands = got["candidates"]
    if got["decision"] == "add":
        if nothing_expected or not _is(cands[0], expected):
            return "wrong_committed"
        if row.get("qty") and str(got.get("qty")) != row["qty"]:
            return "wrong_committed"
        if row.get("unit") and got.get("unit") and got["unit"] != row["unit"]:
            return "wrong_committed"
        return "exact"
    if nothing_expected:
        return "correct_miss"
    return "asked" if any(_is(c, expected) for c in cands) else "missed"


def _tally(rows: list[dict]) -> dict:
    total = len(rows)
    count = {r: sum(1 for x in rows if x["result"] == r) for r in RESULTS}
    rate = lambda n: round(n / total, 4) if total else None  # noqa: E731
    return {"total": total, **count,
            "wrongCommitted": count["wrong_committed"],
            "wrongCommittedRate": rate(count["wrong_committed"]),
            "usefulRate": rate(count["exact"] + count["asked"])}


def replay(container: dict, corpus: list[dict]) -> dict:
    query_bus = container["query_bus"]
    scored = []
    for row in corpus:
        got = query_bus.dispatch(Query(name="inventory.interpretSpoken", params={"text": row["heard"]})).data
        top = got["candidates"][0]["brand"] if got["candidates"] else ""
        scored.append({"id": row.get("id", ""), "engine": row.get("engine", "") or "unknown", "lang": row.get("lang", "") or "unknown",
                       "heard": row["heard"], "expected": row.get("product", ""), "decision": got["decision"],
                       "got": top, "result": _score(row, got)})
    report = _tally(scored)
    report["byEngine"] = {e: _tally([r for r in scored if r["engine"] == e]) for e in sorted({r["engine"] for r in scored})}
    report["byLanguage"] = {l: _tally([r for r in scored if r["lang"] == l]) for l in sorted({r["lang"] for r in scored})}
    report["rows"] = scored
    return report


def format_report(report: dict) -> str:
    def line(label: str, t: dict) -> str:
        pct = lambda v: "-" if v is None else f"{v * 100:.0f}%"  # noqa: E731
        return (f"{label:<12}{t['total']:>6}{t['exact']:>8}{t['asked']:>7}{t['missed']:>8}{t['correct_miss']:>9}"
                f"{t['wrong_committed']:>7}{pct(t['usefulRate']):>9}{pct(t['wrongCommittedRate']):>8}")

    head = f"{'engine':<12}{'n':>6}{'exact':>8}{'asked':>7}{'missed':>8}{'c.miss':>9}{'wrong':>7}{'useful':>9}{'wrong%':>8}"
    out = [head, "-" * len(head)]
    out += [line(e, t) for e, t in report["byEngine"].items()]
    out += ["", f"{'language':<12}" + head[12:], "-" * len(head)]
    out += [line(l, t) for l, t in report["byLanguage"].items()]
    out += ["", line("ALL", report), "",
            "wrong = would have gone on by itself and been the wrong medicine or quantity. Keep it near zero.",
            "useful = exact + asked (the right medicine was understood or offered)."]
    bad = [r for r in report["rows"] if r["result"] in ("wrong_committed", "missed")]
    if bad:
        out += ["", "Worth a look:"] + [f"  [{r['result']}] #{r['id']} {r['engine']} {r['lang']}: heard \"{r['heard']}\" "
                                       f"meant {r['expected']!r} got {r['got']!r}" for r in bad]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score recorded spoken requests against the interpreter.")
    parser.add_argument("corpus", help="CSV file: id,engine,lang,heard,product,qty,unit")
    parser.add_argument("--db", default=None, help="database URL (default: the app's own, RXPHARMA_DB)")
    parser.add_argument("--demo", action="store_true", help="seed the demo catalogue into an empty database first")
    args = parser.parse_args(argv)
    from ..api import build_container
    container = build_container(args.db)
    if args.demo:
        from ..contexts.inventory.seed import seed_demo
        seed_demo(container)
    with open(args.corpus, encoding="utf-8-sig", newline="") as f:
        report = replay(container, read_corpus(f))
    print(format_report(report))
    return 1 if report["wrongCommitted"] else 0


if __name__ == "__main__":
    sys.exit(main())
