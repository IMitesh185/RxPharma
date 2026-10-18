"""Uvicorn entry point — serves the IPC surface on 127.0.0.1 by default (offline-first,
ADR-001). Set RXPHARMA_HOST to open it to the shop network for a second station or a
phone used as the strip camera; off-machine callers then need the shop passcode."""
from __future__ import annotations

import atexit
import os
import threading
import time

import uvicorn

from . import create_app

app = create_app()


def _drain_loop(print_service, interval: float = 0.5) -> None:  # noqa: ANN001
    """Sweep the print outbox forever, off the request path (DP-14). The counter
    is unblocked the moment a bill is queued; this thread does the device work."""
    while True:
        try:
            print_service.drain_once()
        except Exception:  # a bad sweep must never take the server down
            pass
        time.sleep(interval)


def _expiry_loop(expiry_sweep, interval: float = 60.0) -> None:  # noqa: ANN001
    """Transition lots Saleable -> ShortDated -> Expired on the app clock (INV-13),
    off the request path. Idempotent, so re-running is harmless."""
    while True:
        try:
            expiry_sweep.sweep_once()
        except Exception:
            pass
        time.sleep(interval)


def _message_loop(messaging_service, interval: float = 1.0) -> None:  # noqa: ANN001
    """Drain the WhatsApp outbox off the request path (ADR-019). A down courier
    leaves messages queued to send on reconnect — never blocks a workflow."""
    while True:
        try:
            messaging_service.drain_once()
        except Exception:
            pass
        time.sleep(interval)


def _mail_loop(mail_fetch_service, interval: float = 30.0) -> None:  # noqa: ANN001
    """Pull distributor bills from the configured mailbox off the request path.
    A down network / missing config is a no-op; the drop-zone is always the
    fallback. Idempotent by message uid, so re-sweeping is harmless."""
    while True:
        try:
            mail_fetch_service.fetch_once()
        except Exception:
            pass
        time.sleep(interval)


def _integrity_loop(guard, latency, first_after: float = 15 * 60, every: float = 24 * 60 * 60) -> None:  # noqa: ANN001
    """Re-check the whole event log in the background (start-up checks only what is
    new). Runs below normal priority and waits while someone is billing. A mismatch
    stops every write and raises a critical notification."""
    from ..contexts.mailbox.ocr import _lower_priority
    _lower_priority()                 # this thread only - it never serves a request
    time.sleep(first_after)
    while True:
        while latency.counter_busy():
            time.sleep(5)
        try:
            guard.verify_all()
        except Exception:
            pass                      # the guard has recorded the failure; writes are stopped
        time.sleep(every)


def main() -> None:
    from ..kernel.access import host_binding, is_configured, is_local
    host = host_binding()
    cert = os.environ.get("RXPHARMA_TLS_CERT")
    key = os.environ.get("RXPHARMA_TLS_KEY")
    if not is_local(host) and not (cert and key):
        raise SystemExit("LAN access requires RXPHARMA_TLS_CERT and RXPHARMA_TLS_KEY. Leave RXPHARMA_HOST unset for localhost.")
    container = app.state.container
    threading.Thread(target=_drain_loop, args=(container["print_service"],), daemon=True).start()
    threading.Thread(target=_expiry_loop, args=(container["expiry_sweep"],), daemon=True).start()
    threading.Thread(target=_message_loop, args=(container["messaging_service"],), daemon=True).start()
    threading.Thread(target=_mail_loop, args=(container["mail_fetch_service"],), daemon=True).start()
    threading.Thread(target=_integrity_loop, args=(container["integrity"], container["latency"]), daemon=True).start()
    # phones / other PCs: the shop-network listener, if someone allowed it on this PC
    app.state.lan.start_if_enabled()
    # Start the reading worker now (it loads the OCR models in its own process) so the
    # first scanned photo or bill doesn't pay the model load. A PC that cannot afford
    # reading has no worker; its phones read for it.
    reader = container["reader"]
    reader.start()
    atexit.register(reader.close)
    print(f"[reader] {reader.mode}: " + ("ready to read photos" if reader.available
                                         else f"this PC does not read photos ({reader.reason})"), flush=True)
    if not is_local(host) and not is_configured(container["db"]):
        print("[access] Reachable from the network with NO passcode set - other devices "
              "will be refused. Run: python -m rxpharma.tools.access_cli", flush=True)
    uvicorn.run(
        app,
        host=host,
        port=int(os.environ.get("RXPHARMA_PORT", "8765")),
        log_level="info",
        ssl_certfile=cert,
        ssl_keyfile=key,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
