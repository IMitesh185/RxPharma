"""Finding the shop server by name when its address changes.

The pairing QR carries the PC's addresses, but the router may give the PC a new one
next week. So while phones are allowed, the server also announces itself on the
shop network as ``_rxpharma._tcp`` (mDNS / DNS-SD, how a phone finds a printer). The
announcement carries the start of the certificate fingerprint so a phone can pick
out its own shop's server among others; trust still comes only from the full pin
when it connects.

Best effort throughout: if multicast is blocked, phones fall back to the addresses
they already know, then to scanning the QR again.
"""
from __future__ import annotations

import socket
import threading

from .. import API_LEVEL
from .network import local_addresses, server_name

SERVICE = "_rxpharma._tcp.local."


class Announcer:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._zc = None
        self._info = None

    def start(self, port: int, cert_sha256: str) -> None:
        """Announce in the background: registering waits for the network to answer
        its probes, which must not hold up allowing phones."""
        threading.Thread(target=self._register, args=(port, cert_sha256), daemon=True,
                         name="rxpharma-mdns").start()

    def _register(self, port: int, cert_sha256: str) -> None:
        try:
            from zeroconf import IPVersion, ServiceInfo, Zeroconf

            addresses = [socket.inet_aton(a) for a in local_addresses()]
            if not addresses:
                return
            name = server_name()
            info = ServiceInfo(
                SERVICE, f"{name}.{SERVICE}", addresses=addresses, port=port, server=f"{name}.local.",
                properties={"cert": cert_sha256[:16], "api": str(API_LEVEL), "server": name},
            )
            zc = Zeroconf(ip_version=IPVersion.V4Only)
            zc.register_service(info, allow_name_change=True)
            with self._lock:
                self._zc, self._info = zc, info
        except Exception as exc:  # noqa: BLE001 - discovery is a convenience, never fatal
            print(f"[network] could not announce the server by name: {exc}", flush=True)

    def stop(self) -> None:
        with self._lock:
            zc, info = self._zc, self._info
            self._zc = self._info = None
        if zc is None:
            return
        try:
            zc.unregister_service(info)
        finally:
            zc.close()

    @property
    def announcing(self) -> bool:
        with self._lock:
            return self._zc is not None
