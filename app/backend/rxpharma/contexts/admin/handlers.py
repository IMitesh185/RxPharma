"""Admin handlers — the reference command `admin.ping` and query `admin.getPings`."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...contracts.catalog import PingPayload, PingView
from ...contracts.errors import DomainRejection, ErrorCode
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.event_store import NewEvent
from .projectors import PingRow

_AGG = "admin_ping"
_AGG_ID = "singleton"


class PingCommandHandler:
    name = "admin.ping"
    context = "admin"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        try:
            data = PingPayload(**(payload or {}))
        except Exception as exc:  # parse-don't-validate at the boundary (Backend §3 BP-1)
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "ping.payload", str(exc)) from exc
        event = NewEvent(aggregate=_AGG, aggregate_id=_AGG_ID, type="Pinged", payload={"note": data.note})
        return HandlerResult(events=[event], result={"note": data.note})


class GetPingsQueryHandler:
    name = "admin.getPings"

    def read(self, params: dict, session: Session) -> list[dict]:
        rows = session.execute(select(PingRow).order_by(PingRow.seq)).scalars()
        return [
            PingView(id=r.event_id, seq=r.seq, note=r.note, hlc=r.hlc, at=r.at).model_dump()
            for r in rows
        ]


class _DeviceAudit:
    """Pairing and revoking a device go on the shop's record - which device, whose,
    when - without the key, which exists only as a hash in sys_devices. Dispatched by
    the API itself; the public /command endpoint refuses the ``device.`` names."""

    context = "admin"
    event_type = ""

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        device_id = str((payload or {}).get("deviceId") or "")
        if not device_id:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "device.id", "deviceId required")
        fields = {k: str(payload.get(k) or "") for k in ("deviceId", "name", "kind", "owner")}
        return HandlerResult(events=[NewEvent("device", device_id, self.event_type, fields)], result={"ok": True})


class RecordDevicePairedHandler(_DeviceAudit):
    name = "device.recordPaired"
    event_type = "DevicePaired"


class RecordDeviceRevokedHandler(_DeviceAudit):
    name = "device.recordRevoked"
    event_type = "DeviceRevoked"
