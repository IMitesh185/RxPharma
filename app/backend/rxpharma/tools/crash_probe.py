"""Crash probe — proves the M0 acceptance "kill mid-command leaves zero-or-one
committed event". Run as a subprocess and killed via os._exit:

  * mode "precommit"  — append + flush, then die BEFORE commit  -> 0 events persist
  * mode "postcommit" — dispatch a ping (commits), then die     -> 1 event persists

Uses RXPHARMA_DB from the environment so a test can point it at a temp file and
re-open the store afterwards.
"""
from __future__ import annotations

import os
import sys

from ..api import build_container
from ..contracts.envelopes import Command
from ..kernel.event_store import NewEvent


def run(mode: str) -> None:
    container = build_container()
    db = container["db"]
    es = container["event_store"]

    if mode == "precommit":
        # Open a session, append + flush (writes into the uncommitted tx), then die.
        with db.session() as s:
            es.append(s, [NewEvent("admin_ping", "singleton", "Pinged", {"note": "crash"})], correlation="c")
            s.flush()
            os._exit(7)  # no commit -> the tx is discarded on process death
    elif mode == "postcommit":
        container["command_bus"].dispatch(
            Command(name="admin.ping", payload={"note": "crash"}, correlation="c")
        )
        os._exit(7)  # committed already; dying now must not lose the event
    elif mode in ("settle_precommit", "settle_postcommit"):
        # Prove the four-knots settle is all-or-none under a crash (O-1).
        from ..contexts.inventory.seed import seed_demo
        seed_demo(container)
        cb = container["command_bus"]
        sid = cb.dispatch(
            Command(name="sale.start", payload={"customerId": "cust-mehta"}, correlation="probe-start")
        ).result["saleId"]
        cb.dispatch(
            Command(name="sale.addLine", payload={"saleId": sid, "medId": "prod-dolo", "qty": 2}, correlation="probe-add")
        )
        if mode == "settle_postcommit":
            cb.dispatch(Command(name="sale.settle", payload={"saleId": sid, "method": "udhar"}, correlation="probe-settle"))
            os._exit(7)  # all four knots committed; dying must not lose any
        else:  # settle_precommit: append the four knots, then die BEFORE commit
            from ..contexts.billing.handlers import SettleHandler
            from ..kernel.buses import HandlerContext
            with db.session() as s:
                ctx = HandlerContext(s, es, container["clock"], container["idgen"], container["query_bus"])
                hr = SettleHandler().handle({"saleId": sid, "method": "udhar"}, ctx)
                es.append(s, hr.events, correlation="probe-settle")
                s.flush()
                os._exit(7)  # no commit -> none of the four knots persist
    else:  # pragma: no cover
        raise SystemExit(f"unknown mode {mode!r}")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "postcommit")
