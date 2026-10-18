"""Measure strip OCR, matching latency and independently judged outcomes.

Invoices provide candidates, not proof of what was physically delivered. A trial
must be judged against the actual label. Failure reasons distinguish capture
problems such as glare and blur from recognition and identity errors.

These measurements are separate from business stock movements.
"""
from __future__ import annotations

import json
import re
import statistics
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, Integer, String, select
from sqlalchemy.orm import Mapped, mapped_column

from ...contracts.envelopes import Query
from ...kernel.db import Base
from .strip import Candidate, _norm_date, decide, read_strip

# A strip's overprint is far smaller than a bill's body text, and only one frame is
# ever in memory, so it is read larger than the bill cap of 1280.
_STRIP_MAX_SIDE = 2000

_REASONS = {"glare", "blur", "covered", "framing", "misread", "other"}
_SILENT_VERDICTS = {"confident", "match"}      # accepted with nobody looking


def _strips_bucket(count: int) -> int:
    for edge in (1, 6, 12, 20):
        if count <= edge:
            return edge
    return count


class StripTrialRow(Base):
    """One photograph, what we read from it, and what it cost."""

    __tablename__ = "dev_strip_trials"

    trial_id: Mapped[str] = mapped_column(String, primary_key=True)
    at: Mapped[str] = mapped_column(String, nullable=False, default="")
    filename: Mapped[str] = mapped_column(String, nullable=False, default="")
    size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_side: Mapped[int] = mapped_column(Integer, nullable=False, default=_STRIP_MAX_SIDE)

    batch: Mapped[str] = mapped_column(String, nullable=False, default="")
    exp: Mapped[str] = mapped_column(String, nullable=False, default="")
    mfg: Mapped[str] = mapped_column(String, nullable=False, default="")
    mrp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pack: Mapped[str] = mapped_column(String, nullable=False, default="")
    raw_text: Mapped[str] = mapped_column(String, nullable=False, default="")

    fetch_id: Mapped[str] = mapped_column(String, nullable=False, default="")
    candidates: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    matched_batch: Mapped[str] = mapped_column(String, nullable=False, default="")
    matched_name: Mapped[str] = mapped_column(String, nullable=False, default="")
    matched_exp: Mapped[str] = mapped_column(String, nullable=False, default="")
    verdict: Mapped[str] = mapped_column(String, nullable=False, default="")
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)        # score * 1000
    runner_up: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expiry_agrees: Mapped[str] = mapped_column(String, nullable=False, default="")  # yes|no|unknown

    angle: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rotations: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prepare_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ocr_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parse_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    match_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    judged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reason: Mapped[str] = mapped_column(String, nullable=False, default="")
    truth_batch: Mapped[str] = mapped_column(String, nullable=False, default="")
    truth_exp: Mapped[str] = mapped_column(String, nullable=False, default="")
    note: Mapped[str] = mapped_column(String, nullable=False, default="")


def reads_a_whole_strip(text: str) -> bool:
    """Both fields are required for a trial; their presence is not verification."""
    got = read_strip(text or "")
    return bool(got.batch and got.exp)


class StripCaptureRow(Base):
    """How a photograph was taken: the phone, its camera strategy, torch, exposure,
    resolution, how many strips shared the photo, which slot, which attempt and the
    light. Kept beside the trial (not in it) so older databases need no migration."""

    __tablename__ = "dev_strip_capture"

    trial_id: Mapped[str] = mapped_column(String, primary_key=True)
    source: Mapped[str] = mapped_column(String, nullable=False, default="")       # counter|receiving|mat|pc-webcam|gun
    device_id: Mapped[str] = mapped_column(String, nullable=False, default="")
    device_model: Mapped[str] = mapped_column(String, nullable=False, default="")
    android_api: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    app_version: Mapped[str] = mapped_column(String, nullable=False, default="")
    profile: Mapped[str] = mapped_column(String, nullable=False, default="")      # capability-profile id
    strategy: Mapped[str] = mapped_column(String, nullable=False, default="")     # A|B|C
    torch: Mapped[str] = mapped_column(String, nullable=False, default="")        # off|on|polariser
    exposure_ns: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    iso: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exposure_comp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ae_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    af_mode: Mapped[str] = mapped_column(String, nullable=False, default="")
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    strips_per_photo: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    slot: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    lighting: Mapped[str] = mapped_column(String, nullable=False, default="")
    sharpness: Mapped[int] = mapped_column(Integer, nullable=False, default=0)    # * 1000
    glare: Mapped[int] = mapped_column(Integer, nullable=False, default=0)        # * 1000
    burst: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    burst_pick: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reader: Mapped[str] = mapped_column(String, nullable=False, default="")       # phone|pc


_TORCH = {"off", "on", "polariser"}
_STRATEGY = {"A", "B", "C"}
_LIGHTING = {"daylight", "tube", "led", "dim"}
_READER = {"phone", "pc"}


def _num(value, cast=int, low=0, high=2_000_000_000):  # noqa: ANN001, ANN202
    try:
        number = cast(value)
    except (TypeError, ValueError):
        return cast(0)
    return cast(min(max(number, low), high))


def clean_meta(meta: dict | None, source: str = "") -> dict:
    """What a phone (or the capture page) says about how it took a photo, made safe to
    store: unknown keys dropped, strings cut, numbers bounded, enumerations checked."""
    m = meta or {}

    def text(key: str, limit: int = 60) -> str:
        return str(m.get(key) or "").strip()[:limit]

    def pick(key: str, allowed: set[str]) -> str:
        value = text(key, 20)
        return value if value in allowed else ""

    return {
        "source": text("source", 20) or source, "deviceModel": text("deviceModel"), "androidApi": _num(m.get("androidApi"), high=100),
        "appVersion": text("appVersion", 30), "profile": text("profile", 80), "strategy": pick("strategy", _STRATEGY),
        "torch": pick("torch", _TORCH), "exposureTimeNs": _num(m.get("exposureTimeNs"), high=60_000_000_000),
        "iso": _num(m.get("iso"), high=1_000_000), "exposureCompensation": _num(m.get("exposureCompensation"), low=-100, high=100),
        "aeLocked": bool(m.get("aeLocked")), "afMode": text("afMode", 30),
        "width": _num(m.get("width"), high=100000), "height": _num(m.get("height"), high=100000),
        "stripsPerPhoto": max(1, _num(m.get("stripsPerPhoto"), high=200)), "slot": _num(m.get("slot"), high=200),
        "attempt": max(1, _num(m.get("attempt"), high=100)), "lighting": pick("lighting", _LIGHTING),
        "sharpness": _num(m.get("sharpness"), float, 0.0, 1e9), "glare": _num(m.get("glare"), float, 0.0, 1.0),
        "burst": max(1, _num(m.get("burst"), high=50)), "burstPick": _num(m.get("burstPick"), high=50),
        "reader": pick("reader", _READER), "trial": bool(m.get("trial")),
    }


def _capture_row(trial_id: str, meta: dict, device_id: str = "") -> StripCaptureRow:
    return StripCaptureRow(
        trial_id=trial_id, source=meta["source"], device_id=device_id, device_model=meta["deviceModel"],
        android_api=meta["androidApi"], app_version=meta["appVersion"], profile=meta["profile"],
        strategy=meta["strategy"], torch=meta["torch"], exposure_ns=meta["exposureTimeNs"], iso=meta["iso"],
        exposure_comp=meta["exposureCompensation"], ae_locked=meta["aeLocked"], af_mode=meta["afMode"],
        width=meta["width"], height=meta["height"], strips_per_photo=meta["stripsPerPhoto"], slot=meta["slot"],
        attempt=meta["attempt"], lighting=meta["lighting"], sharpness=int(round(meta["sharpness"] * 1000)),
        glare=int(round(meta["glare"] * 1000)), burst=meta["burst"], burst_pick=meta["burstPick"],
        reader=meta["reader"],
    )


def _capture_view(c: StripCaptureRow) -> dict:
    return {
        "source": c.source, "deviceId": c.device_id, "deviceModel": c.device_model, "androidApi": c.android_api,
        "appVersion": c.app_version, "profile": c.profile, "strategy": c.strategy, "torch": c.torch,
        "exposureTimeNs": c.exposure_ns, "iso": c.iso, "exposureCompensation": c.exposure_comp,
        "aeLocked": c.ae_locked, "afMode": c.af_mode, "captureWidth": c.width, "captureHeight": c.height,
        "stripsPerPhoto": c.strips_per_photo, "slot": c.slot, "attempt": c.attempt, "lighting": c.lighting,
        "sharpness": c.sharpness / 1000, "glare": c.glare / 1000, "burst": c.burst, "burstPick": c.burst_pick,
        "reader": c.reader,
    }


def _row_view(r: StripTrialRow) -> dict:
    return {
        "trialId": r.trial_id, "at": r.at, "filename": r.filename, "size": r.size,
        "width": r.width, "height": r.height, "maxSide": r.max_side,
        "batch": r.batch, "exp": r.exp, "mfg": r.mfg, "mrp": r.mrp, "pack": r.pack,
        "fetchId": r.fetch_id, "candidates": r.candidates,
        "matchedBatch": r.matched_batch, "matchedName": r.matched_name,
        "matchedExp": r.matched_exp, "verdict": r.verdict,
        "score": r.score / 1000, "runnerUp": r.runner_up / 1000,
        "expiryAgrees": r.expiry_agrees,
        "angle": r.angle, "rotations": r.rotations,
        "prepareMs": r.prepare_ms, "ocrMs": r.ocr_ms, "parseMs": r.parse_ms,
        "matchMs": r.match_ms, "totalMs": r.total_ms,
        "judged": r.judged, "correct": r.correct, "reason": r.reason,
        "truthBatch": r.truth_batch, "truthExp": r.truth_exp, "note": r.note,
    }


class StripTrialService:
    """Runs a photograph through the reader and keeps the result. Off the command
    bus on purpose: OCR takes seconds and must never sit inside a write transaction."""

    def __init__(self, db, query_bus, max_side: int = _STRIP_MAX_SIDE, reader=None) -> None:  # noqa: ANN001
        from ..mailbox.reading import LocalReader
        self._db = db
        self._qb = query_bus
        self._max_side = max_side
        self._reader = reader or LocalReader()

    def _bill_lines(self, fetch_id: str) -> list[dict]:
        if not fetch_id:
            return []
        try:
            data = self._qb.dispatch(Query(name="mailbox.getBillLines", params={"fetchId": fetch_id})).data
        except Exception:
            return []
        return list((data or {}).get("lines") or [])

    def read(self, data: bytes, filename: str = "", fetch_id: str = "", max_side: int | None = None,
             capture: dict | None = None) -> dict:
        from ..mailbox.reading import RECEIVING

        started = time.perf_counter()
        cap = max_side or self._max_side
        run = self._reader.read_image(data, priority=RECEIVING, accept=reads_a_whole_strip, max_side=cap)

        t0 = time.perf_counter()
        got = read_strip(run.read.text)
        parse_ms = int((time.perf_counter() - t0) * 1000)

        lines = self._bill_lines(fetch_id)
        t1 = time.perf_counter()
        candidates = [Candidate(batch_id=str(index), batch_no=str(line.get("batchNo") or ""),
                                exp=str(line.get("exp") or "")) for index, line in enumerate(lines)]
        found = decide(got, candidates) if lines else None
        match_ms = int((time.perf_counter() - t1) * 1000)

        line = lines[int(found.batch_id)] if found and found.batch_id else {}
        bill_exp = str(line.get("exp") or "")
        agrees = found.expiry_agrees if found else "unknown"

        row = StripTrialRow(
            trial_id=f"trial-{uuid.uuid4().hex[:12]}",
            at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            filename=filename, size=len(data), width=run.width, height=run.height, max_side=cap,
            batch=got.batch, exp=got.exp, mfg=got.mfg, mrp=got.mrp, pack=got.pack,
            raw_text=run.read.text[:8000],
            fetch_id=fetch_id, candidates=len(lines),
            matched_batch=found.batch_no if found else "",
            matched_name=str(line.get("medName") or ""),
            matched_exp=bill_exp,
            verdict=found.verdict if found else "",
            score=int(round((found.score if found else 0.0) * 1000)),
            runner_up=int(round((found.runner_up if found else 0.0) * 1000)),
            expiry_agrees=agrees,
            angle=run.angle, rotations=run.rotations,
            prepare_ms=run.prepare_ms, ocr_ms=run.ocr_ms, parse_ms=parse_ms, match_ms=match_ms,
            total_ms=int((time.perf_counter() - started) * 1000),
        )
        meta = clean_meta(capture, source="pc-webcam") if capture else None
        if meta is not None:
            meta["width"] = meta["width"] or run.width
            meta["height"] = meta["height"] or run.height
        with self._db.begin() as s:
            s.add(row)
            if meta is not None:
                s.flush()
                s.add(_capture_row(row.trial_id, meta))
        out = _row_view(row)
        if meta is not None:
            out.update(_capture_view(_capture_row(row.trial_id, meta)))
        out["rawText"] = row.raw_text
        return out

    def log_station(self, *, source: str, meta: dict, text: str, verdict: str, matched_batch: str = "",
                    matched_name: str = "", matched_exp: str = "", candidates: int = 0, score: float = 0.0,
                    runner_up: float = 0.0, expiry_agrees: str = "unknown", ocr_ms: int = 0, total_ms: int = 0,
                    size: int = 0, filename: str = "", device: dict | None = None, prepare_ms: int = 0) -> dict:
        """Keep one strip a phone scanned, with how it was taken, so it can be judged
        later. Only done when the phone says it is in trial mode."""
        got = read_strip(text or "")
        clean = clean_meta(meta, source=source)
        clean["source"] = source
        row = StripTrialRow(
            trial_id=f"trial-{uuid.uuid4().hex[:12]}",
            at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            filename=filename[:120], size=size, width=clean["width"], height=clean["height"],
            batch=got.batch, exp=got.exp, mfg=got.mfg, mrp=got.mrp, pack=got.pack, raw_text=(text or "")[:8000],
            candidates=candidates, matched_batch=matched_batch, matched_name=matched_name, matched_exp=matched_exp,
            verdict=verdict, score=int(round(score * 1000)), runner_up=int(round(runner_up * 1000)),
            expiry_agrees=expiry_agrees, prepare_ms=prepare_ms, ocr_ms=ocr_ms, total_ms=total_ms,
        )
        with self._db.begin() as s:
            s.add(row)
            s.flush()
            s.add(_capture_row(row.trial_id, clean, (device or {}).get("deviceId", "")))
        out = _row_view(row)
        out.update(_capture_view(_capture_row(row.trial_id, clean, (device or {}).get("deviceId", ""))))
        return out

    def judge(self, trial_id: str, correct: bool, reason: str = "",
              truth_batch: str = "", truth_exp: str = "", note: str = "") -> dict:
        with self._db.begin() as s:
            row = s.get(StripTrialRow, trial_id)
            if row is None:
                return {"ok": False, "reason": "not_found"}
            row.judged = True
            row.correct = bool(correct)
            row.reason = reason if reason in _REASONS else ("" if correct else "other")
            row.truth_batch = truth_batch.strip()
            row.truth_exp = truth_exp.strip()
            row.note = note.strip()[:400]
            view = _row_view(row)
            capture = s.get(StripCaptureRow, trial_id)
            if capture is not None:
                view.update(_capture_view(capture))
        return {"ok": True, "trial": view}

    def trials(self, limit: int = 300, unjudged: bool = False) -> list[dict]:
        with self._db.session() as s:
            stmt = select(StripTrialRow).order_by(StripTrialRow.at.desc()).limit(limit)
            if unjudged:
                stmt = stmt.where(StripTrialRow.judged.is_(False))
            rows = s.scalars(stmt).all()
            captures = {c.trial_id: c for c in s.scalars(
                select(StripCaptureRow).where(StripCaptureRow.trial_id.in_([r.trial_id for r in rows])))}
            out = []
            for r in rows:
                view = _row_view(r)
                if r.trial_id in captures:
                    view.update(_capture_view(captures[r.trial_id]))
                out.append(view)
            return out

    def experiment(self, min_judged: int = 100) -> dict:
        """Every way of capturing, side by side, against the bar a scanner has to clear.

        A strip counts as "silently accepted" when the system called it a match with no
        person looking and it was judged wrong - the one failure that must not happen.
        The bar: right batch >= 99%, nothing wrong silently accepted, a second aim on
        under 10% of strips. Time per strip is reported, not gated. Fewer than
        ``min_judged`` judged strips in a group is "not enough to say".
        """
        with self._db.session() as s:
            rows = list(s.execute(select(StripTrialRow, StripCaptureRow).join(
                StripCaptureRow, StripCaptureRow.trial_id == StripTrialRow.trial_id)).all())
        groups: dict[tuple, list] = {}
        for trial, cap in rows:
            key = (cap.source, cap.device_model, cap.strategy, cap.torch, _strips_bucket(cap.strips_per_photo), cap.lighting)
            groups.setdefault(key, []).append((trial, cap))
        report = []
        for (source, model, strategy, torch, bucket, lighting), items in sorted(groups.items()):
            judged = [t for t, _ in items if t.judged]
            right = sum(1 for t in judged if t.correct)
            silent = sum(1 for t in judged if not t.correct and t.verdict in _SILENT_VERDICTS)
            retried = sum(1 for _, c in items if c.attempt > 1)
            times = sorted(t.total_ms for t, _ in items)
            right_share = right / len(judged) if judged else 0.0
            second_aim = retried / len(items)
            enough = len(judged) >= min_judged
            passed = enough and right_share >= 0.99 and silent == 0 and second_aim < 0.10
            report.append({
                "source": source, "deviceModel": model, "strategy": strategy, "torch": torch,
                "stripsPerPhoto": bucket, "lighting": lighting, "strips": len(items), "judged": len(judged),
                "rightBatch": round(right_share, 4), "silentWrong": silent, "secondAim": round(second_aim, 4),
                "medianMs": int(statistics.median(times)), "p90Ms": times[min(len(times) - 1, int(len(times) * 0.9))],
                "enoughData": enough,
                "gate": "pass" if passed else ("not enough judged strips" if not enough else "fail"),
            })
        return {"minJudged": min_judged, "bar": {"rightBatch": 0.99, "silentWrong": 0, "secondAim": 0.10},
                "groups": report}

    def summary(self) -> dict:
        with self._db.session() as s:
            rows = list(s.scalars(select(StripTrialRow)).all())
        total = len(rows)
        if not total:
            return {"total": 0}
        judged = [r for r in rows if r.judged]
        reasons: dict[str, int] = {}
        for r in judged:
            if not r.correct and r.reason:
                reasons[r.reason] = reasons.get(r.reason, 0) + 1
        verdicts: dict[str, int] = {}
        for r in rows:
            if r.verdict:
                verdicts[r.verdict] = verdicts.get(r.verdict, 0) + 1
        times = sorted(r.total_ms for r in rows)
        return {
            "total": total,
            "batchRead": sum(1 for r in rows if r.batch),
            "expiryRead": sum(1 for r in rows if r.exp),
            "bothFields": sum(1 for r in rows if r.batch and r.exp),
            "oneRotation": sum(1 for r in rows if r.rotations == 1),
            "verdicts": verdicts,
            "expiryAgrees": sum(1 for r in rows if r.expiry_agrees == "yes"),
            "expiryDisagrees": sum(1 for r in rows if r.expiry_agrees == "no"),
            "judged": len(judged),
            "correct": sum(1 for r in judged if r.correct),
            "reasons": reasons,
            "medianMs": int(statistics.median(times)),
            "p90Ms": times[min(len(times) - 1, int(len(times) * 0.9))],
            "slowestMs": times[-1],
        }

    def export(self) -> str:
        return json.dumps(self.trials(limit=5000), indent=2)


def _month_key(text: str) -> str:
    """A printed month as MM/YY, whichever way round it was written.

    A strip prints ``04/28`` and a bill may carry ``2028-04``; comparing the raw
    strings would call two identical dates different, which would turn the expiry
    check — the whole basis of the second vote — into noise.
    """
    got = _norm_date(text or "")
    if got:
        return got
    parts = re.findall(r"\d+", text or "")
    if len(parts) < 2:
        return ""
    first, second = parts[0], parts[1]
    year, month = (first, second) if len(first) == 4 else (second, first)
    try:
        m = int(month)
    except ValueError:
        return ""
    return f"{m:02d}/{year[-2:]}" if 1 <= m <= 12 else ""


def _same_month(a: str, b: str) -> bool:
    key = _month_key(a)
    return bool(key) and key == _month_key(b)
