"""Administration context (M0 seed). Owns the reference command `admin.ping`
and its projection. Later milestones add users/sessions/devices/backup/config.
"""
from __future__ import annotations

from . import projectors as projectors  # noqa: F401  (registers the adm_ping table on Base)
from . import handlers as handlers  # noqa: F401


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    """Composition hook: wire this context's handlers + projectors to the buses."""
    from .handlers import (
        GetPingsQueryHandler,
        PingCommandHandler,
        RecordDevicePairedHandler,
        RecordDeviceRevokedHandler,
    )
    from .projectors import PingProjector

    command_bus.register(PingCommandHandler())
    command_bus.register(RecordDevicePairedHandler())
    command_bus.register(RecordDeviceRevokedHandler())
    query_bus.register(GetPingsQueryHandler())
    projections.register(PingProjector())
