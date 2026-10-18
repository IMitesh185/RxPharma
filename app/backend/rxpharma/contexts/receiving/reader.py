"""Read product, batch and expiry evidence without assuming the shelf is complete."""
from __future__ import annotations

import time

from ...contracts.envelopes import Query
from .strip import Candidate, StripDecision, decide, read_strip

# A strip's overprint is far smaller than a bill's body text and only one frame is
# ever in memory, so it is read at full size — shrinking it makes recognition
# markedly slower, because every crop is then upscaled again per box.
_STRIP_MAX_SIDE = 2000
_NAME_THRESHOLD = 0.75

# The brand is the largest thing printed. Reading only the biggest few boxes is
# what brings a scan inside the time a pharmacist can hold a strip still.
_BIG_BOXES = 5

_ROTATIONS = 4


def _lines(text: str) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


class StripReadService:
    """Runs one photograph through OCR, the product master and the shelf batches."""

    def __init__(self, query_bus, max_side: int = _STRIP_MAX_SIDE, reader=None) -> None:  # noqa: ANN001
        from ..mailbox.reading import LocalReader
        self._qb = query_bus
        self._max_side = max_side
        self._reader = reader or LocalReader()

    def _q(self, name: str, params: dict):  # noqa: ANN202
        return self._qb.dispatch(Query(name=name, params=params)).data

    def identify(self, text: str) -> dict:
        return self._q("inventory.identifyFromText",
                       {"lines": _lines(text), "threshold": _NAME_THRESHOLD}) or {}

    def candidates(self, med_id: str) -> list[Candidate]:
        if not med_id:
            return []
        rows = self._q("inventory.getProductBatches", {"medId": med_id}) or []
        return [
            Candidate(
                batch_id=r.get("batchId", ""), batch_no=r.get("batchNo", ""),
                exp=r.get("exp", ""), mrp=int(r.get("mrp") or 0), qty=int(r.get("qty") or 0),
            )
            for r in rows
        ]

    def _verified_read(self, text: str) -> bool:
        found = read_strip(text)
        if not found.batch or not found.exp:
            return False
        ident = self.identify(text)
        if not ident.get("confident"):
            return False
        return decide(found, self.candidates(ident.get("productId", ""))).verdict == "confident"

    def read(self, data: bytes, med_id: str = "", max_side: int | None = None) -> dict:
        from ..mailbox.reading import COUNTER

        t0 = time.perf_counter()
        run = self._reader.read_image(        # raises ReaderUnavailable / ReaderBusy; the API says why
            data,
            priority=COUNTER,                 # someone is waiting on this one
            accept=self._verified_read,
            max_side=max_side or self._max_side,
            keep=_BIG_BOXES,
            enough=self._verified_read,
            limit=_ROTATIONS,
            yield_cpu=False,
        )
        timings = {"prepareMs": run.prepare_ms, "ocrMs": run.ocr_ms, "rotations": run.rotations,
                   "angle": run.angle, "width": run.width, "height": run.height}
        return self._answer(run.read.text, med_id, t0, timings)

    def read_text(self, text: str, med_id: str = "") -> dict:
        """The same answer for text a phone already read: no image, so only the catalogue
        and the shelf are consulted."""
        return self._answer(text, med_id, time.perf_counter(), {})

    def _answer(self, text: str, med_id: str, t0: float, timings: dict) -> dict:
        t1 = time.perf_counter()

        found = read_strip(text)
        ident = self.identify(text)
        product_id = ident.get("productId", "") or med_id
        shelf = self.candidates(product_id)
        out, verdict, reason = self._choose(found, shelf)
        if not ident.get("confident") and verdict == "confident":
            verdict = "check"
            reason = "the medicine identity needs verification"

        return {
            "verdict": verdict,
            "reason": reason,
            "medId": product_id,
            "medName": ident.get("brand", ""),
            "medScore": ident.get("score", 0),
            "medMatchedText": ident.get("matchedText", ""),
            "medVerified": bool(ident.get("confident")),
            "medCandidates": ident.get("candidates", []),
            "batchId": out.batch_id,
            "batchNo": out.batch_no,
            "expiryAgrees": out.expiry_agrees,
            "score": round(out.score, 3),
            "runnerUp": round(out.runner_up, 3),
            "candidates": len(shelf),
            "shelf": [c.batch_no for c in shelf],
            "batchOptions": [{"batchId": candidate.batch_id, "batchNo": candidate.batch_no,
                              "exp": candidate.exp, "mrp": candidate.mrp, "qty": candidate.qty}
                             for candidate in shelf],
            "read": {
                "batch": found.batch, "exp": found.exp, "mfg": found.mfg,
                "mrp": found.mrp, "pack": found.pack,
            },
            "rawText": text,
            "timings": {
                "prepareMs": timings.get("prepareMs", 0), "ocrMs": timings.get("ocrMs", 0),
                "decideMs": int((time.perf_counter() - t1) * 1000),
                "totalMs": int((time.perf_counter() - t0) * 1000),
                "rotations": timings.get("rotations", 0), "angle": timings.get("angle", 0),
                "width": timings.get("width", 0), "height": timings.get("height", 0),
            },
        }

    def _choose(self, found, shelf: list[Candidate]) -> tuple[StripDecision, str, str]:  # noqa: ANN001
        if not shelf:
            return StripDecision(read=found), "unmatched", "could not tell which medicine this is"

        out = decide(found, shelf)
        if out.verdict == "unmatched" and not found.batch:
            return out, "unmatched", f"{len(shelf)} batches in stock and the overprint could not be read"
        return out, out.verdict, out.reason
