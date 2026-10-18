"""Whether phones and other PCs may reach this server, and where they find it.

Off by default: the backend serves only this PC (127.0.0.1) until someone at this PC
allows phones. Then a second listener answers on the shop network, HTTPS only, with
the server's own certificate (kernel/tls.py). The loopback listener for this PC's
own screen is untouched either way.
"""
from __future__ import annotations

import ipaddress
import os
import socket

from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, Database

DEFAULT_LAN_PORT = int(os.environ.get("RXPHARMA_LAN_PORT", "8766"))


class NetworkRow(Base):
    __tablename__ = "sys_network"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="main")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    port: Mapped[int] = mapped_column(Integer, default=DEFAULT_LAN_PORT)


def load(db: Database) -> tuple[bool, int]:
    with db.session() as s:
        row = s.get(NetworkRow, "main")
        return (bool(row.enabled), int(row.port)) if row is not None else (False, DEFAULT_LAN_PORT)


def save(db: Database, enabled: bool, port: int | None = None) -> None:
    with db.begin() as s:
        row = s.get(NetworkRow, "main")
        if row is None:
            row = NetworkRow(id="main", enabled=enabled, port=port or DEFAULT_LAN_PORT)
            s.add(row)
        row.enabled = enabled
        if port is not None:
            row.port = port


def _usable(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.version == 4 and ip.is_private and not ip.is_loopback and not ip.is_link_local


def local_addresses() -> list[str]:
    """This PC's addresses on private networks, the one the default route uses first.
    A phone tries them in order; the certificate pin makes a wrong one harmless."""
    found: list[str] = []
    try:   # no packet is sent: connecting a UDP socket only picks the outgoing interface
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.254.254.254", 1))
            primary = probe.getsockname()[0]
            if _usable(primary):
                found.append(primary)
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = info[4][0]
            if _usable(address) and address not in found:
                found.append(address)
    except OSError:
        pass
    return found


def server_name() -> str:
    return socket.gethostname() or "rxpharma"


FIREWALL_RULE = "RxPharma phones"


def firewall_rule_state() -> str:
    """Whether Windows Firewall has the inbound rule for phones: present, missing
    or unknown (not Windows, or the firewall could not be asked). Reading the rules
    needs no administrator rights."""
    import subprocess

    if os.name != "nt":
        return "unknown"
    try:
        out = subprocess.run(
            ["netsh", "advfirewall", "firewall", "show", "rule", f"name={FIREWALL_RULE}"],
            capture_output=True, text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return "present" if out.returncode == 0 and FIREWALL_RULE in out.stdout else "missing"


def request_firewall_rule(port: int) -> bool:
    """Ask Windows (one administrator prompt on this PC) to let phones reach the port.
    Shop routers are usually classed Public, so every profile is allowed, but only
    from this PC's own subnet. Returns whether the prompt could be shown."""
    if os.name != "nt":
        return False
    import ctypes

    args = (f'advfirewall firewall add rule name="{FIREWALL_RULE}" dir=in action=allow '
            f"protocol=TCP localport={int(port)} profile=any remoteip=localsubnet")
    try:
        result = ctypes.windll.shell32.ShellExecuteW(None, "runas", "netsh", args, None, 0)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        return False
    return int(result) > 32          # ShellExecute returns > 32 on success
