"""Reading a photographed mat, slot by slot, against the bill being received.

The photograph is straightened once (``mat.rectify``); each occupied slot is cut from
the full-resolution image and read by the PC's reader at ``MAT`` priority, so a counter
scan always goes first. Every read slot is recorded as a scan on the station's receiving
bill - exactly what a single-strip scan from a phone does - so it is proposed, never
accepted: a person confirms it against the bill line. Slots finish one at a time and
each is delivered to the station's screen as it does.

Nothing here decides what reaches stock.
"""
from __future__ import annotations

import os
import re
import shutil
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor

from ...contracts.envelopes import Command
from ...contracts.errors import DomainRejection, InfraError
from ..mailbox.reading import MAT, ReaderBusy, ReaderUnavailable
from . import mat as matlib
from .strip import read_strip

_ID = re.compile(r"^[A-Za-z0-9-]{4,40}$")
_KEEP_MATS = 20
_KEEP_S = 24 * 3600.0
_SLOT_STATES = ("pending", "read", "empty", "unreadable")


def valid_mat_id(mat_id: str) -> bool:
    return bool(_ID.match(mat_id or ""))


def _usable(text: str) -> bool:
    found = read_strip(text)
    return bool(found.batch and found.exp)


class MatService:
    def __init__(self, db, command_bus, reader, board, changes, mats_dir: str, scans_dir: str,  # noqa: ANN001
                 trials=None, workers: int = 2, clock=time.time) -> None:  # noqa: ANN001
        self._db = db
        self._cb = command_bus
        self._reader = reader
        self._board = board
        self._changes = changes
        self._mats_dir = mats_dir
        self._scans_dir = scans_dir
        self._trials = trials
        self._clock = clock
        self._lock = threading.Lock()
        self._mats: dict[str, dict] = {}
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="mat")

    # -- starting ------------------------------------------------------------------
    def start(self, *, station: str, receipt_id: str, mat_id: str, data: bytes, layout: str | None,
              only: list[int] | None, meta: dict | None, device: dict) -> tuple[dict, Future]:
        """Straighten the photo and queue the slots. Raises ``matlib.MatNotFound`` when the
        markers cannot place the sheet. Returns the start summary and the job's future."""
        image = matlib.decode_image(data)
        rect = matlib.rectify(image, layout)
        wanted = [n for n in (only or range(1, rect.layout.slots + 1)) if 1 <= n <= rect.layout.slots]
        meta = dict(meta or {})

        with self._lock:
            entry = self._mats.get(mat_id)
            if entry is not None and (entry["station"] != station or entry["layout"] != rect.layout.name
                                      or entry["receiptId"] != receipt_id):
                raise ValueError("this mat id belongs to another sheet")
            if entry is None:
                entry = {"matId": mat_id, "station": station, "layout": rect.layout.name, "receiptId": receipt_id,
                         "state": "reading", "pxPerMm": round(rect.seen_px_per_mm, 2), "textPx": rect.text_px,
                         "warnings": list(rect.warnings), "slots": {}, "created": self._clock(), "running": 0,
                         "device": device}
                self._mats[mat_id] = entry
            else:
                entry.update(pxPerMm=round(rect.seen_px_per_mm, 2), textPx=rect.text_px,
                             warnings=list(rect.warnings), device=device)
            attempts = {}
            for n in wanted:
                old = entry["slots"].get(n)
                attempts[n] = (old["attempt"] + 1) if old else 1
            for n in wanted:
                old = entry["slots"].get(n)
                if old and old.get("scanId") and old.get("status") in ("proposed", ""):
                    self._discard(receipt_id, old["scanId"], device)
                entry["slots"][n] = _slot(n, attempts[n], "pending")
            entry["state"] = "reading"
            entry["running"] += 1
            self._trim_locked()
        self._tell(station, mat_id, device)

        job = self._pool.submit(self._process, entry, image, rect, wanted, attempts, meta, device, len(data))
        return {"matId": mat_id, "layout": rect.layout.name, "slots": rect.layout.slots, "found": rect.found,
                "pxPerMm": round(rect.seen_px_per_mm, 2), "textPx": rect.text_px,
                "warnings": list(rect.warnings), "state": "reading"}, job

    # -- reading ---------------------------------------------------------------------
    def _process(self, entry: dict, image, rect, wanted: list[int], attempts: dict[int, int],  # noqa: ANN001
                 meta: dict, device: dict, size: int) -> None:
        try:
            self._read_all(entry, image, rect, wanted, attempts, meta, device, size)
        except Exception as exc:               # a crash must not leave the phone waiting on a mat for ever
            with self._lock:
                for n in wanted:
                    slot = entry["slots"].get(n)
                    if slot is not None and slot["state"] == "pending":
                        entry["slots"][n] = {**slot, "state": "unreadable", "reason": f"reading failed ({type(exc).__name__})"}
                entry["running"] -= 1
                if entry["running"] <= 0:
                    entry["state"] = "done"
            self._tell(entry["station"], entry["matId"], device)

    def _read_all(self, entry: dict, image, rect, wanted: list[int], attempts: dict[int, int],  # noqa: ANN001
                  meta: dict, device: dict, size: int) -> None:
        mat_id, station, receipt_id = entry["matId"], entry["station"], entry["receiptId"]
        crops = {n: matlib.slot_crop(image, rect, n) for n in wanted}
        occupied = sum(1 for c in crops.values() if c.occupied)
        height, width = image.shape[:2]
        reader_gone: str | None = None
        for n in wanted:
            crop, attempt = crops[n], attempts[n]
            scan_id = f"mat-{mat_id}-{n}-{attempt}"
            started = time.perf_counter()
            slot = _slot(n, attempt, "empty", scan_id=scan_id)
            if crop.occupied:
                jpeg = matlib.encode_jpeg(crop.image)
                self._keep_crop(mat_id, n, jpeg)
                slot = self._read_slot(slot, jpeg, receipt_id, device, reader_gone)
                if slot["state"] == "unreadable" and slot.get("_gone"):
                    reader_gone = slot["reason"]
                slot.pop("_gone", None)
                if slot.get("scanId") and slot["verdict"] != "match" and slot["state"] != "empty":
                    self._keep_evidence(receipt_id, slot["scanId"], jpeg)
            slot["ms"] = int((time.perf_counter() - started) * 1000)
            self._log_trial(slot, meta, width, height, size, occupied, device)
            with self._lock:
                entry["slots"][n] = slot
            self._deliver(station, entry, slot, device)
        with self._lock:
            self._mark_duplicates_locked(entry)
            entry["running"] -= 1
            if entry["running"] <= 0:
                entry["state"] = "done"
        self._tell(station, mat_id, device)

    def _read_slot(self, slot: dict, jpeg: bytes, receipt_id: str, device: dict, reader_gone: str | None) -> dict:
        if reader_gone:
            return {**slot, "state": "unreadable", "reason": reader_gone}
        t0 = time.perf_counter()
        try:
            run = self._reader.read_image(jpeg, priority=MAT, accept=_usable, max_side=2000, limit=4)
            text = run.read.text
        except ReaderUnavailable as exc:
            reason = f"This PC cannot read photos ({exc})."
            return {**slot, "state": "unreadable", "reason": reason, "_gone": True}
        except ReaderBusy as exc:
            return {**slot, "state": "unreadable", "reason": str(exc)}
        slot = {**slot, "text": text[:4000], "ocrMs": int((time.perf_counter() - t0) * 1000)}
        command = Command(
            name="receiving.recordScan", correlation=f"scan-{slot['scanId']}",
            payload={"scanId": slot["scanId"], "receiptId": receipt_id, "text": text, "readerVersion": "pc:mat",
                     "lineHint": ""},
            actor=(device.get("owner") or device.get("name")) or None, device=device.get("deviceId") or None)
        try:
            done = self._cb.dispatch(command)
        except DomainRejection as dr:
            return {**slot, "state": "unreadable", "reason": dr.message}
        except InfraError as ie:
            return {**slot, "state": "unreadable", "reason": ie.message}
        proposal = (done.result or {}).get("proposal") or {}
        verdict = proposal.get("verdict", "")
        return {**slot, "state": "read" if verdict not in ("", "unread") else "unreadable",
                "verdict": verdict or "unread", "lineId": proposal.get("lineId", ""),
                "medName": proposal.get("medName", ""), "batchNo": proposal.get("batchNo", ""),
                "exp": proposal.get("exp", ""), "reason": proposal.get("reason", ""),
                "flags": list(proposal.get("flags") or []), "status": "proposed", "_proposal": proposal}

    def _discard(self, receipt_id: str, scan_id: str, device: dict) -> None:
        try:
            self._cb.dispatch(Command(
                name="receiving.discardScan", correlation=f"discard-{scan_id}",
                payload={"receiptId": receipt_id, "scanId": scan_id},
                actor=(device.get("owner") or device.get("name")) or None, device=device.get("deviceId") or None))
        except (DomainRejection, InfraError):
            pass                       # already confirmed or discarded: nothing to take back

    @staticmethod
    def _mark_duplicates_locked(entry: dict) -> None:
        """Two strips for one bill line: say so. A line can truly have several packs, so
        this is a note for the person, never a refusal."""
        first: dict[str, int] = {}
        for n in sorted(entry["slots"]):
            slot = entry["slots"][n]
            line = slot.get("lineId")
            if slot["state"] != "read" or not line or slot["verdict"] not in ("match", "check"):
                slot["duplicateOf"] = None
                continue
            slot["duplicateOf"] = first.get(line)
            first.setdefault(line, n)

    # -- keeping -----------------------------------------------------------------------
    def _keep_crop(self, mat_id: str, slot: int, jpeg: bytes) -> None:
        path = os.path.join(self._mats_dir, mat_id, f"{slot}.jpg")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(jpeg)

    def _keep_evidence(self, receipt_id: str, scan_id: str, jpeg: bytes) -> None:
        """The same place a single-strip scan keeps what a person has to look at."""
        path = os.path.join(self._scans_dir, receipt_id, f"{scan_id}.jpg")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(jpeg)

    def crop_path(self, mat_id: str, slot: int) -> str | None:
        if not valid_mat_id(mat_id):
            return None
        path = os.path.join(self._mats_dir, mat_id, f"{int(slot)}.jpg")
        return path if os.path.exists(path) else None

    def _trim_locked(self) -> None:
        now = self._clock()
        for mat_id in [m for m, e in self._mats.items() if now - e["created"] > _KEEP_S]:
            self._forget_locked(mat_id)
        while len(self._mats) > _KEEP_MATS:
            self._forget_locked(min(self._mats, key=lambda m: self._mats[m]["created"]))

    def _forget_locked(self, mat_id: str) -> None:
        self._mats.pop(mat_id, None)
        shutil.rmtree(os.path.join(self._mats_dir, mat_id), ignore_errors=True)

    # -- telling the screen --------------------------------------------------------------
    def _deliver(self, station: str, entry: dict, slot: dict, device: dict) -> None:
        payload = {**_public_slot(slot), "matId": entry["matId"], "receiptId": entry["receiptId"]}
        delivered = self._board.deliver(station, "slot", slot["scanId"], device, payload)
        if delivered is not None:
            self._changes.announce("station", station, "ScanResult", device=device.get("deviceId", ""),
                                   scanId=slot["scanId"])
        self._tell(station, entry["matId"], device)

    def _tell(self, station: str, mat_id: str, device: dict) -> None:
        self._changes.announce("station", station, "MatProgress", device=device.get("deviceId", ""), matId=mat_id)

    def _log_trial(self, slot: dict, meta: dict, width: int, height: int, size: int, occupied: int,
                   device: dict) -> None:
        if not (meta.get("trial") and self._trials and slot["state"] != "empty"):
            return
        proposal = slot.get("_proposal") or {}
        try:
            self._trials.log_station(
                source="mat", meta={**meta, "slot": slot["slot"], "attempt": slot["attempt"], "reader": "pc",
                                    "stripsPerPhoto": int(meta.get("stripsPerPhoto") or occupied),
                                    "width": width, "height": height},
                text=slot.get("text", ""), verdict=slot.get("verdict", ""), matched_batch=slot.get("batchNo", ""),
                matched_name=slot.get("medName", ""), matched_exp=slot.get("exp", ""),
                candidates=0, score=0.0, runner_up=0.0, expiry_agrees="unknown" if not proposal else
                ("no" if "expiry_differs" in (proposal.get("flags") or []) else "yes"),
                ocr_ms=slot.get("ocrMs", 0), total_ms=slot.get("ms", 0), size=size,
                filename=slot["scanId"], device=device)
        except Exception:
            pass                       # measuring must never get in the way of receiving

    # -- asking --------------------------------------------------------------------------
    def view(self, mat_id: str) -> dict | None:
        with self._lock:
            entry = self._mats.get(mat_id)
            if entry is None:
                return None
            slots = [_public_slot(entry["slots"][n]) for n in sorted(entry["slots"])]
            head = {k: entry[k] for k in ("matId", "layout", "receiptId", "state", "pxPerMm", "textPx", "warnings")}
            head["station"] = entry["station"]
        self._refresh_status(head["receiptId"], slots)
        head["slots"] = slots
        head["summary"] = _summary(slots)
        return head

    def _refresh_status(self, receipt_id: str, slots: list[dict]) -> None:
        from .projectors import ScanRow
        ids = [s["scanId"] for s in slots if s.get("scanId") and s["state"] == "read"]
        if not ids:
            return
        with self._db.session() as s:
            status = {i: (s.get(ScanRow, i).status if s.get(ScanRow, i) is not None else "") for i in ids}
        for slot in slots:
            if slot.get("scanId") in status and status[slot["scanId"]]:
                slot["status"] = status[slot["scanId"]]

    def wait(self, future: Future, timeout: float = 600.0) -> None:
        future.result(timeout=timeout)


def _slot(n: int, attempt: int, state: str, scan_id: str = "") -> dict:
    return {"slot": n, "attempt": attempt, "state": state, "scanId": scan_id, "text": "", "verdict": "",
            "lineId": "", "medName": "", "batchNo": "", "exp": "", "reason": "", "flags": [],
            "duplicateOf": None, "status": ""}


def _public_slot(slot: dict) -> dict:
    return {k: v for k, v in slot.items() if not k.startswith("_") and k not in ("ms", "ocrMs")}


def _summary(slots: list[dict]) -> dict:
    read = [s for s in slots if s["state"] == "read"]
    return {
        "total": len(slots), "read": len(read),
        "matched": sum(1 for s in read if s["verdict"] == "match"),
        "check": sum(1 for s in read if s["verdict"] in ("check", "ambiguous")),
        "unmatched": sum(1 for s in read if s["verdict"] in ("not_on_bill", "unmatched")),
        "empty": sum(1 for s in slots if s["state"] == "empty"),
        "unreadable": sum(1 for s in slots if s["state"] == "unreadable"),
    }
