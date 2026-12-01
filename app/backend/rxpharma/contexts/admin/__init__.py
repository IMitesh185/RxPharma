"""Administration context (M0 seed). Owns the reference command `admin.ping`
and its projection. Later milestones add users/sessions/devices/backup/config.
"""
from __future__ import annotations

from . import projectors as projectors  # noqa: F401  (registers the adm_ping table on Base)
from . import handlers as handlers  # noqa: F401


def register(command_bus, query_bus, projections) -> None:  # noqa: ANN001
    """Composition hook: wire this context's handlers + projectors to the buses."""
    from .handlers import (
        BackupNowHandler,
        GetCctvReferencesQuery,
        GetPingsQueryHandler,
        GetShopStateQuery,
        MarkCctvReviewedHandler,
        PingCommandHandler,
        RecordDevicePairedHandler,
        RecordDeviceRevokedHandler,
        SetShopStateHandler,
        VerifyBackupHandler,
    )
    from .projectors import CctvRefProjector, PingProjector, ShopStateProjector

    for h in (
        PingCommandHandler(), RecordDevicePairedHandler(), RecordDeviceRevokedHandler(),
        SetShopStateHandler(), BackupNowHandler(), VerifyBackupHandler(), MarkCctvReviewedHandler(),
    ):
        command_bus.register(h)
    for q in (GetPingsQueryHandler(), GetShopStateQuery(), GetCctvReferencesQuery()):
        query_bus.register(q)
    for p in (PingProjector(), ShopStateProjector(), CctvRefProjector()):
        projections.register(p)
