"""Admin projections — `adm_ping`, `adm_shop_state` (Owner Present/Away, operator role,
backup status), and `adm_cctv_refs` (Phase 1 timestamp + camera-channel indexing)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from sqlalchemy import Boolean, Integer, String, delete
from sqlalchemy.orm import Mapped, Session, mapped_column

from ...kernel.db import Base
from ...kernel.event_store import EventRow


class PingRow(Base):
    __tablename__ = "adm_ping"

    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    seq: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String)
    hlc: Mapped[str] = mapped_column(String)
    at: Mapped[str] = mapped_column(String)


class ShopStateRow(Base):
    __tablename__ = "adm_shop_state"

    id: Mapped[str] = mapped_column(String, primary_key=True, default="main")
    owner_present: Mapped[bool] = mapped_column(Boolean, default=True)
    operator_role: Mapped[str] = mapped_column(String, default="owner")   # owner | staff
    operator_name: Mapped[str] = mapped_column(String, default="Priya")
    owner_phone: Mapped[str] = mapped_column(String, default="")
    cctv_dvr_name: Mapped[str] = mapped_column(String, default="")
    cctv_cameras_json: Mapped[str] = mapped_column(String, default='["Counter 1", "Cash Drawer", "Receiving Desk"]')
    backup_dir: Mapped[str] = mapped_column(String, default="")
    last_backup_at: Mapped[str] = mapped_column(String, default="")
    last_backup_path: Mapped[str] = mapped_column(String, default="")
    last_restore_check_at: Mapped[str] = mapped_column(String, default="")
    last_restore_ok: Mapped[bool] = mapped_column(Boolean, default=False)


class CctvRefRow(Base):
    """Phase 1 CCTV index: links high-consequence pharmacy events to local DVR timestamps
    and camera labels without touching video feeds or biometric identification."""
    __tablename__ = "adm_cctv_refs"

    ref_id: Mapped[str] = mapped_column(String, primary_key=True)
    event_type: Mapped[str] = mapped_column(String, index=True)
    entity_id: Mapped[str] = mapped_column(String, index=True)
    summary: Mapped[str] = mapped_column(String, default="")
    camera_label: Mapped[str] = mapped_column(String, default="Counter 1")
    dvr_name: Mapped[str] = mapped_column(String, default="")
    occurred_at: Mapped[str] = mapped_column(String, index=True)
    clip_start_iso: Mapped[str] = mapped_column(String, default="")
    clip_end_iso: Mapped[str] = mapped_column(String, default="")
    review_status: Mapped[str] = mapped_column(String, default="indexed")   # indexed | reviewed


class PingProjector:
    name = "adm_ping"
    context = "admin"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type == "Pinged"

    def apply(self, session: Session, ev: EventRow) -> None:
        # idempotent by event_id: applying the same event twice is a no-op.
        if session.get(PingRow, ev.event_id) is not None:
            return
        payload = json.loads(ev.payload)
        session.add(PingRow(event_id=ev.event_id, seq=ev.seq, note=payload["note"], hlc=ev.hlc, at=ev.wall))

    def reset(self, session: Session) -> None:
        session.execute(delete(PingRow))


class ShopStateProjector:
    name = "adm_shop_state"
    context = "admin"
    version = 1

    def handles(self, event_type: str) -> bool:
        return event_type in ("ShopStateUpdated", "BackupCompleted", "BackupVerified")

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        row = session.get(ShopStateRow, "main")
        if row is None:
            row = ShopStateRow(id="main")
            session.add(row)
        if ev.type == "ShopStateUpdated":
            if "ownerPresent" in p:
                row.owner_present = bool(p["ownerPresent"])
            if "operatorRole" in p:
                row.operator_role = str(p["operatorRole"] or "owner")
            if "operatorName" in p:
                row.operator_name = str(p["operatorName"] or "Priya")
            if "ownerPhone" in p:
                row.owner_phone = str(p["ownerPhone"] or "")
            if "cctvDvrName" in p:
                row.cctv_dvr_name = str(p["cctvDvrName"] or "")
            if "cctvCameras" in p:
                row.cctv_cameras_json = json.dumps(list(p["cctvCameras"] or []))
            if "backupDir" in p:
                row.backup_dir = str(p["backupDir"] or "")
        elif ev.type == "BackupCompleted":
            row.last_backup_at = ev.wall
            row.last_backup_path = str(p.get("path") or "")
            if "restoreOk" in p:
                row.last_restore_check_at = ev.wall
                row.last_restore_ok = bool(p["restoreOk"])
        elif ev.type == "BackupVerified":
            row.last_restore_check_at = ev.wall
            row.last_restore_ok = bool(p.get("ok"))

    def reset(self, session: Session) -> None:
        session.execute(delete(ShopStateRow))


def _window(wall_iso: str) -> tuple[str, str]:
    try:
        dt = datetime.fromisoformat(wall_iso.replace("Z", "+00:00"))
        return (dt - timedelta(seconds=30)).isoformat(), (dt + timedelta(seconds=60)).isoformat()
    except ValueError:
        return wall_iso, wall_iso


class CctvRefProjector:
    name = "adm_cctv_refs"
    context = "admin"
    version = 1

    _TYPES = (
        "UdharExtended",
        "DeliveryHandedOver",
        "CashCounted",
        "DiscrepancyRaised",
        "BadDebtMarked",
        "CreditApprovalDecided",
        "CustomerReturnRecorded",
        "ShopStateUpdated",
    )

    def handles(self, event_type: str) -> bool:
        return event_type in self._TYPES or event_type == "CctvRefReviewed"

    def apply(self, session: Session, ev: EventRow) -> None:
        p = json.loads(ev.payload)
        if ev.type == "CctvRefReviewed":
            row = session.get(CctvRefRow, p["refId"])
            if row is not None:
                row.review_status = "reviewed"
            return
        if session.get(CctvRefRow, ev.event_id) is not None:
            return
        if ev.type == "ShopStateUpdated" and "ownerPresent" not in p:
            return
        shop = session.get(ShopStateRow, "main")
        dvr = shop.cctv_dvr_name if shop else ""
        try:
            cams = json.loads(shop.cctv_cameras_json) if shop else []
        except Exception:
            cams = []
        default_counter = cams[0] if len(cams) > 0 else "Counter 1"
        default_drawer = cams[1] if len(cams) > 1 else default_counter
        default_recv = cams[2] if len(cams) > 2 else default_counter

        if ev.type == "UdharExtended":
            cam = default_counter
            entity = p.get("customerId", "")
            amt = int(p.get("amount") or 0)
            summary = f"Udhaar ₹{amt / 100:.2f}" + (f" ({p['buyerName']})" if p.get("buyerName") else "")
        elif ev.type == "DeliveryHandedOver":
            cam = default_counter
            entity = p.get("deliveryId", "")
            summary = f"Delivery handed to {p.get('receiver', 'proxy')}"
        elif ev.type == "CashCounted":
            cam = default_drawer
            entity = p.get("date", "")
            summary = f"Cash drawer count ₹{int(p.get('amount') or 0) / 100:.2f}"
        elif ev.type == "DiscrepancyRaised":
            cam = default_recv
            entity = p.get("receiptId", "")
            summary = f"Receiving {p.get('kind', 'issue')} ({p.get('qty', 0)})"
        elif ev.type == "BadDebtMarked":
            cam = default_drawer
            entity = p.get("customerId", "")
            summary = f"Udhaar write-off ₹{int(p.get('amount') or 0) / 100:.2f}"
        elif ev.type == "CustomerReturnRecorded":
            cam = default_counter
            entity = p.get("saleId", "")
            summary = f"Customer return: {p.get('medName', '')} ({p.get('qty', 0)}) · ₹{int(p.get('refundAmount') or 0) / 100:.2f}"
        elif ev.type == "ShopStateUpdated":
            cam = default_counter
            entity = "owner_presence"
            state_txt = "Present" if p.get("ownerPresent") else "Away"
            summary = f"Owner toggled to {state_txt} on PC (temporary Phase 1 control)"
        else:  # CreditApprovalDecided
            cam = default_counter
            entity = p.get("customerId", "")
            summary = f"Owner credit approval: {p.get('decision', '')}"

        start_iso, end_iso = _window(ev.wall)
        session.add(CctvRefRow(
            ref_id=ev.event_id, event_type=ev.type, entity_id=entity,
            summary=summary, camera_label=cam, dvr_name=dvr,
            occurred_at=ev.wall, clip_start_iso=start_iso, clip_end_iso=end_iso,
            review_status="indexed",
        ))

    def reset(self, session: Session) -> None:
        session.execute(delete(CctvRefRow))
