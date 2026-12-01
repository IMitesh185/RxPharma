"""Admin handlers — `admin.ping`, Owner Presence / Operator Role (`admin.setShopState`),
local backup + restore drill (`admin.backupNow`, `admin.verifyBackup`), and Phase 1
CCTV timestamp reference queries (`cctv.getReferences`, `cctv.markReviewed`)."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...contracts.catalog import PingPayload, PingView
from ...contracts.errors import DomainRejection, ErrorCode
from ...kernel.buses import HandlerContext, HandlerResult
from ...kernel.event_store import EventRow, NewEvent
from .projectors import CctvRefRow, PingRow, ShopStateRow

_AGG = "admin_ping"
_AGG_ID = "singleton"


def _default_shop_state() -> dict:
    return {
        "ownerPresent": True,
        "operatorRole": "owner",
        "operatorName": "Priya",
        "ownerPhone": "",
        "cctvDvrName": "",
        "cctvCameras": ["Counter 1", "Cash Drawer", "Receiving Desk"],
        "backupDir": "",
        "lastBackupAt": "",
        "lastBackupPath": "",
        "lastRestoreCheckAt": "",
        "lastRestoreOk": False,
    }


def _shop_state_view(row: ShopStateRow | None) -> dict:
    if row is None:
        return _default_shop_state()
    try:
        cams = json.loads(row.cctv_cameras_json) if row.cctv_cameras_json else []
    except Exception:
        cams = []
    return {
        "ownerPresent": bool(row.owner_present),
        "operatorRole": row.operator_role or "owner",
        "operatorName": row.operator_name or "Priya",
        "ownerPhone": row.owner_phone or "",
        "cctvDvrName": row.cctv_dvr_name or "",
        "cctvCameras": cams or ["Counter 1", "Cash Drawer", "Receiving Desk"],
        "backupDir": row.backup_dir or "",
        "lastBackupAt": row.last_backup_at or "",
        "lastBackupPath": row.last_backup_path or "",
        "lastRestoreCheckAt": row.last_restore_check_at or "",
        "lastRestoreOk": bool(row.last_restore_ok),
    }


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


class SetShopStateHandler:
    name = "admin.setShopState"
    context = "admin"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        p = dict(payload or {})
        allowed: dict = {}
        if "ownerPresent" in p:
            allowed["ownerPresent"] = bool(p["ownerPresent"])
        if "operatorRole" in p:
            role = str(p["operatorRole"] or "owner")
            if role not in ("owner", "staff"):
                raise DomainRejection(ErrorCode.VALIDATION_FAILED, "operatorRole", "role must be owner or staff")
            allowed["operatorRole"] = role
        if "operatorName" in p:
            allowed["operatorName"] = str(p["operatorName"] or "Priya")[:80]
        if "ownerPhone" in p:
            allowed["ownerPhone"] = str(p["ownerPhone"] or "").strip()[:20]
        if "cctvDvrName" in p:
            allowed["cctvDvrName"] = str(p["cctvDvrName"] or "").strip()[:80]
        if "cctvCameras" in p:
            allowed["cctvCameras"] = [str(c).strip()[:50] for c in (p["cctvCameras"] or []) if str(c).strip()][:8]
        if "backupDir" in p:
            allowed["backupDir"] = str(p["backupDir"] or "").strip()[:300]
        if not allowed:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "shopState", "nothing to update")
        ev = NewEvent("shop_state", "main", "ShopStateUpdated", allowed)
        current = _shop_state_view(ctx.session.get(ShopStateRow, "main"))
        current.update(allowed)
        return HandlerResult(events=[ev], result=current)


class GetShopStateQuery:
    name = "admin.getShopState"

    def read(self, params: dict, session: Session) -> dict:
        return _shop_state_view(session.get(ShopStateRow, "main"))


def _verify_sqlite_backup(path: Path) -> tuple[bool, int, str]:
    if not path.exists():
        return False, 0, "backup file not found"
    conn = sqlite3.connect(str(path))
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()
        ok = bool(integrity and str(integrity[0]).lower() == "ok")
        events_cnt = int(conn.execute("SELECT count(*) FROM sys_event_store").fetchone()[0])
        return ok, events_cnt, "" if ok else str(integrity)
    except Exception as exc:
        return False, 0, str(exc)
    finally:
        conn.close()


class BackupNowHandler:
    name = "admin.backupNow"
    context = "admin"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        shop = ctx.session.get(ShopStateRow, "main")
        raw_dir = str((payload or {}).get("backupDir") or (shop.backup_dir if shop else "") or "").strip()
        target_dir = Path(raw_dir) if raw_dir else Path(os.getcwd()) / "db-backup"
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        dest = target_dir / f"rxpharma-backup-{stamp}.db"
        if dest.exists():
            dest.unlink()
        db_url = str(ctx.session.get_bind().url)
        if ":memory:" in db_url:
            raise DomainRejection(ErrorCode.VALIDATION_FAILED, "backup", "cannot VACUUM INTO from in-memory database")
        # Create consistent point-in-time SQLite snapshot and immediately run restore integrity verification.
        bind = ctx.session.get_bind()
        with bind.connect() as raw_conn:
            raw_conn.exec_driver_sql(f"VACUUM INTO '{str(dest).replace(chr(39), chr(39)*2)}'")
        ok, event_count, err = _verify_sqlite_backup(dest)
        if not ok:
            raise DomainRejection(ErrorCode.INTEGRITY_FAILURE, "backup.verify", f"backup failed verification: {err}")
        ev = NewEvent("shop_state", "main", "BackupCompleted", {
            "path": str(dest), "eventCount": event_count, "restoreOk": ok,
        })
        return HandlerResult(events=[ev], result={"path": str(dest), "eventCount": event_count, "restoreOk": ok})


class VerifyBackupHandler:
    name = "admin.verifyBackup"
    context = "admin"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        shop = ctx.session.get(ShopStateRow, "main")
        raw_path = str((payload or {}).get("path") or (shop.last_backup_path if shop else "") or "").strip()
        if not raw_path:
            raise DomainRejection(ErrorCode.NOT_FOUND, "backup", "no backup file to verify")
        ok, event_count, err = _verify_sqlite_backup(Path(raw_path))
        ev = NewEvent("shop_state", "main", "BackupVerified", {"path": raw_path, "ok": ok, "eventCount": event_count})
        return HandlerResult(events=[ev], result={"path": raw_path, "ok": ok, "eventCount": event_count, "error": err})


class GetCctvReferencesQuery:
    name = "cctv.getReferences"

    def read(self, params: dict, session: Session) -> list[dict]:
        stmt = select(CctvRefRow)
        if params.get("eventType"):
            stmt = stmt.where(CctvRefRow.event_type == params["eventType"])
        limit = min(max(int(params.get("limit") or 100), 1), 300)
        rows = session.execute(stmt.order_by(CctvRefRow.occurred_at.desc()).limit(limit)).scalars()
        return [{
            "refId": r.ref_id, "eventType": r.event_type, "entityId": r.entity_id,
            "summary": r.summary, "cameraLabel": r.camera_label, "dvrName": r.dvr_name,
            "occurredAt": r.occurred_at, "clipStartIso": r.clip_start_iso, "clipEndIso": r.clip_end_iso,
            "reviewStatus": r.review_status,
        } for r in rows]


class MarkCctvReviewedHandler:
    name = "cctv.markReviewed"
    context = "admin"

    def handle(self, payload: dict, ctx: HandlerContext) -> HandlerResult:
        ref_id = str((payload or {}).get("refId") or "")
        if not ref_id or ctx.session.get(CctvRefRow, ref_id) is None:
            raise DomainRejection(ErrorCode.NOT_FOUND, "cctv", "reference not found")
        return HandlerResult(events=[NewEvent("cctv_ref", ref_id, "CctvRefReviewed", {"refId": ref_id})], result={"ok": True})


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
