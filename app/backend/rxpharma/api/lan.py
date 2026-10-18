"""The shop-network listener: HTTPS for phones and other PCs, beside the loopback one.

It serves the same app (same command bus, same database) on another port, in its own
thread, so allowing or stopping phones never restarts the backend or touches this
PC's own screen.
"""
from __future__ import annotations

import threading
import time

from ..kernel import network
from ..kernel.discovery import Announcer
from ..kernel.tls import ServerCertificate, ensure_certificate

_FIREWALL_CHECK_S = 30.0


class LanListener:
    def __init__(self, app, db, tls_dir: str, announce: bool = True) -> None:  # noqa: ANN001
        self._app = app
        self._db = db
        self._tls_dir = tls_dir
        self._lock = threading.Lock()
        self._server = None
        self._thread: threading.Thread | None = None
        self._cert: ServerCertificate | None = None
        self._announcer = Announcer() if announce else None
        self._firewall = ("unknown", float("-inf"))
        self.port: int | None = None

    @property
    def running(self) -> bool:
        return self._server is not None and self._server.started and not self._server.should_exit

    def certificate(self) -> ServerCertificate:
        if self._cert is None:
            self._cert = ensure_certificate(self._tls_dir)
        return self._cert

    def start(self, port: int) -> int:
        """Start listening on the shop network; returns the port actually bound."""
        import uvicorn

        with self._lock:
            if self.running:
                return self.port or port
            cert = self.certificate()
            config = uvicorn.Config(
                self._app, host="0.0.0.0", port=port, log_level="warning",
                ssl_certfile=cert.certfile, ssl_keyfile=cert.keyfile, ssl_keyfile_password=cert.password,
                proxy_headers=False,
            )
            server = uvicorn.Server(config)
            thread = threading.Thread(target=server.run, name="rxpharma-lan", daemon=True)
            thread.start()
            deadline = time.monotonic() + 15
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.05)
            if not server.started:
                server.should_exit = True
                raise OSError(f"could not listen on port {port} - is another program using it?")
            self._server, self._thread = server, thread
            self.port = server.servers[0].sockets[0].getsockname()[1] if server.servers else port
            if self._announcer is not None:
                self._announcer.start(self.port, cert.sha256)
            return self.port

    def stop(self) -> None:
        with self._lock:
            if self._announcer is not None:
                try:
                    self._announcer.stop()
                except Exception:  # noqa: BLE001
                    pass
            if self._server is not None:
                self._server.should_exit = True
                if self._thread is not None:
                    self._thread.join(10)
            self._server, self._thread, self.port = None, None, None

    def start_if_enabled(self) -> None:
        enabled, port = network.load(self._db)
        if enabled:
            try:
                self.start(port)
            except OSError as exc:
                print(f"[network] phones cannot connect: {exc}", flush=True)

    def firewall(self) -> str:
        state, checked = self._firewall
        if time.monotonic() - checked > _FIREWALL_CHECK_S:
            state = network.firewall_rule_state()
            self._firewall = (state, time.monotonic())
        return state

    def status(self) -> dict:
        enabled, port = network.load(self._db)
        return {
            "enabled": enabled,
            "running": self.running,
            "port": self.port or port,
            "hosts": network.local_addresses(),
            "serverName": network.server_name(),
            "certSha256": self._cert.sha256 if self._cert is not None else None,
            "announcing": bool(self._announcer and self._announcer.announcing),
            "firewall": self.firewall() if enabled else "unknown",
        }
