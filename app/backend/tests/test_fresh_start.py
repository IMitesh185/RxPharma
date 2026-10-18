"""A shop that starts the app fresh gets every table. A regression: a read model whose module is imported only when its
context registers was created AFTER the database tables, so the first start of a new process lacked its table, while a
test process that had happened to import it earlier did not notice."""
from __future__ import annotations

import subprocess
import sys

# every read-model and ledger table added since the voice rebuild began
TABLES = ["ldg_name_aliases", "ldg_movements", "ldg_purchase_lines", "rx_records", "rx_items", "rx_fills",
          "rx_prescriptions", "vc_outcomes", "inv_recalls", "inv_recall_exposure", "proc_customer_orders"]

HEAD = """
import os, sys, tempfile
os.environ["RXPHARMA_MDNS"] = "0"
os.environ["RXPHARMA_TLS_DIR"] = tempfile.mkdtemp()
from sqlalchemy import inspect
from rxpharma.api import build_container
from rxpharma.contracts.envelopes import Command, Query
c = build_container("sqlite:///" + sys.argv[1])
"""

TABLES_PROBE = HEAD + """
have = set(inspect(c["db"].engine).get_table_names())
print("MISSING:" + ",".join(t for t in sys.argv[2:] if t not in have))
"""

# what the first real use of a fresh install does: settle a name, then refold every read model from the events
USE_PROBE = HEAD + """
c["command_bus"].dispatch(Command(name="catalogue.confirmName", correlation="fresh-1",
                                  payload={"name": "NOTHING 5 TAB", "action": "ignore"}))
with c["db"].begin() as s:
    for p in c["projections"].projectors:
        c["projections"].rebuild(s, p)
print("NAMES:" + str(len(c["query_bus"].dispatch(Query(name="ledger.getUnmatchedNames", params={})).data)))
"""


def _run(code: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", code, *args], capture_output=True, text=True, timeout=180)


def test_a_fresh_process_creates_every_table(tmp_path):
    run = _run(TABLES_PROBE, (tmp_path / "fresh.db").as_posix(), *TABLES)
    assert run.returncode == 0, run.stderr[-800:]
    assert run.stdout.strip().splitlines()[-1] == "MISSING:", run.stdout


def test_the_first_use_of_a_fresh_process_can_settle_a_name_and_rebuild_its_read_models(tmp_path):
    run = _run(USE_PROBE, (tmp_path / "use.db").as_posix())
    assert run.returncode == 0, run.stderr[-800:]
    assert run.stdout.strip().splitlines()[-1] == "NAMES:0"
