from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from rxpharma.api import build_container
from rxpharma.contracts.envelopes import Command
from rxpharma.kernel.event_store import EventStore

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _run_probe(db_url: str, mode: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, RXPHARMA_DB=db_url)
    return subprocess.run(
        [sys.executable, "-m", "rxpharma.tools.crash_probe", mode],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
    )


def _count(db_url: str) -> int:
    c = build_container(db_url)
    with c["db"].session() as s:
        return len(EventStore.all_ordered(s))


def test_crash_leaves_zero_or_one_committed_event(tmp_path):
    db_url = f"sqlite:///{(tmp_path / 'crash.db').as_posix()}"

    # 1. die BEFORE commit -> zero events survive
    p1 = _run_probe(db_url, "precommit")
    assert p1.returncode == 7, p1.stderr.decode(errors="ignore")
    assert _count(db_url) == 0

    # 2. die AFTER commit -> exactly one event survives
    p2 = _run_probe(db_url, "postcommit")
    assert p2.returncode == 7, p2.stderr.decode(errors="ignore")
    assert _count(db_url) == 1

    # 3. retry with the same correlation -> still one (idempotent replay)
    c = build_container(db_url)
    res = c["command_bus"].dispatch(Command(name="admin.ping", payload={"note": "crash"}, correlation="c"))
    assert res.replayed is True
    assert _count(db_url) == 1


def _types(db_url: str) -> list[str]:
    c = build_container(db_url)
    with c["db"].session() as s:
        return [e.type for e in EventStore.all_ordered(s)]


def test_settle_four_knots_all_or_none_under_crash(tmp_path):
    """O-1: the four-knots settle either fully commits or leaves nothing."""
    # die BEFORE commit -> none of the four knots persist
    db1 = f"sqlite:///{(tmp_path / 's1.db').as_posix()}"
    p1 = _run_probe(db1, "settle_precommit")
    assert p1.returncode == 7, p1.stderr.decode(errors="ignore")
    t1 = _types(db1)
    assert "SaleSettled" not in t1
    assert "StockDecremented" not in t1
    assert "UdharExtended" not in t1

    # die AFTER commit -> all four knots persist together
    db2 = f"sqlite:///{(tmp_path / 's2.db').as_posix()}"
    p2 = _run_probe(db2, "settle_postcommit")
    assert p2.returncode == 7, p2.stderr.decode(errors="ignore")
    t2 = _types(db2)
    assert "SaleSettled" in t2
    assert "StockDecremented" in t2
    assert "UdharExtended" in t2
