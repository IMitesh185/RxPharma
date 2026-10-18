"""OCR fallback for scanned/photographed bill PDFs (Receiving import, Stage 2).

A phone photo of a paper bill has no text layer, so text extraction reads nothing.
This turns the picture into text (RapidOCR / ONNX, fully offline, models bundled)
so the same field extraction can read the distributor, invoice no and totals.

It is deliberately lazy + degrading: heavy imports happen on first use, the engine
is cached, and if OCR isn't installed the whole thing returns "" (the caller then
reports ``needs_ocr`` — never a fabricated value).

Phone photos arrive at any orientation, so the image is read at up to four
rotations. Reading all four is slow and memory-hungry, and the shop PC may have
only 4GB while the counter is in use, so the caller passes an ``accept`` test and
we STOP at the first rotation that reads a whole bill (its number, payable total
and issuer). That is also SAFER than picking the best score: on the real sideways
photo the upside-down read scored 102.2 against the correct 103.8 — a 1.6-point
margin — yet reported the wrong total, while it fails the accept test outright.
When nothing passes we fall back to the best-scoring read, so a hard bill is no
worse off than before. A bill that also arrives as CSV/Excel is read from that
instead and never reaches OCR at all.

Memory is bounded deliberately: pages are streamed one at a time (never all held
at once) and each is capped to ``_MAX_SIDE`` on its long edge. The work also runs
at below-normal thread priority so the counter never stutters.
"""
from __future__ import annotations

import io
import itertools
import threading
import time
from dataclasses import dataclass, field

# Long-edge cap. Measured on the real scanned bill: 1280 keeps every value exact
# and takes the peak from 422MB to 337MB; below ~1024 the read degrades and 800
# misread the bill total, so this is deliberately not pushed further.
_MAX_SIDE = 1280

_engine = None
_tried = False
_lock = threading.Lock()
_last_angle = 0        # orientation that last read a bill — tried first next time


@dataclass(frozen=True)
class OcrBox:
    """One piece of recognised text and WHERE it sat on the page. The position is what
    lets a bill's table be rebuilt; reading order alone scrambles the columns."""

    x: float
    y: float
    w: float
    h: float
    text: str

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


@dataclass
class OcrRead:
    text: str = ""
    boxes: list[OcrBox] = field(default_factory=list)


def _get_engine():  # noqa: ANN202
    global _engine, _tried
    with _lock:                       # boot warm-up + sweep can race; load once
        if not _tried:
            _tried = True
            try:
                from rapidocr_onnxruntime import RapidOCR
                t0 = time.perf_counter()
                # We brute-force all four page rotations below, so RapidOCR's own
                # per-line angle classifier (0/180 only) is redundant work on every
                # box at every rotation -> disable it (faster, no accuracy loss here).
                _engine = RapidOCR(use_angle_cls=False)
                print(f"[ocr] engine loaded in {time.perf_counter() - t0:.1f}s", flush=True)
            except Exception:
                _engine = None      # not installed / failed to load -> honest no-op
    return _engine


def warm_up() -> None:
    """Load the OCR engine ahead of time (called on a daemon thread at startup) so
    the first scanned bill doesn't pay the one-time model-load cost on the sweep."""
    _get_engine()


def _lower_priority() -> None:
    """Drop this sweep below normal priority so OCR yields the CPU to the counter
    on a small machine. Best-effort: unsupported platforms just keep going."""
    try:
        import ctypes
        k32 = ctypes.windll.kernel32                       # type: ignore[attr-defined]
        k32.SetThreadPriority(k32.GetCurrentThread(), -1)  # THREAD_PRIORITY_BELOW_NORMAL
    except Exception:
        pass


def _prepare(data: bytes, max_side: int | None = None):  # noqa: ANN202
    """One image as RGB, turned upright by EXIF when the phone recorded it, and
    capped on its long edge to bound the memory spike.

    A strip carries far smaller print than a bill and arrives one at a time, so the
    caller may raise the cap for it; the bill default stays where it was measured.
    """
    from PIL import Image, ImageOps
    cap = max_side or _MAX_SIDE
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    if max(img.size) > cap:
        scale = cap / max(img.size)
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))))
    return img


def _iter_images(path: str):  # noqa: ANN201
    """Stream the embedded images one at a time — a multi-page scanned bill must
    never hold every page in memory at once."""
    import pypdf
    try:
        reader = pypdf.PdfReader(path)
    except Exception:
        return
    for pg in reader.pages:
        try:
            images = list(pg.images)
        except Exception:
            continue
        for im in images:
            try:
                yield _prepare(im.data)
            except Exception:
                continue


def _angle_order(limit: int = 0) -> list[int]:
    """Rotations to try, most likely first: bills from one shop's camera keep
    arriving the same way up, so the angle that last worked is tried first.

    ``limit`` caps how many are attempted. A strip held up to a counter camera is
    upright or turned sideways; upside-down costs seconds and never pays.
    """
    order = [0, 90, 180, 270]
    if _last_angle in order:
        order.remove(_last_angle)
        order.insert(0, _last_angle)
    return order[:limit] if limit else order


def _boxes_of(engine, np_img):  # noqa: ANN001, ANN202
    """Where the text is. The cheap half of a read, and it is charged once."""
    try:
        found, _ = engine.text_detector(np_img)
    except Exception:
        return None
    if found is None or len(found) < 1:
        return None
    return engine.sorted_boxes(found)


def _tallest_first(dt_boxes) -> list[int]:  # noqa: ANN001
    """Box indices, biggest text first — which on a strip means the brand."""
    heights = []
    for i, box in enumerate(dt_boxes):
        ys = [float(p[1]) for p in box]
        heights.append((max(ys) - min(ys), i))
    heights.sort(reverse=True)
    return [i for _, i in heights]


def _recognise(engine, np_img, dt_boxes, picks) -> tuple[list[str], list[OcrBox], float]:  # noqa: ANN001
    """Read just the chosen boxes. Recognition is charged per box, so this is the
    half of the cost we can actually control."""
    if not picks:
        return [], [], 0.0
    chosen = [dt_boxes[i] for i in picks]
    try:
        crops = engine.get_crop_img_list(np_img, chosen)
        results, _ = engine.text_recognizer(crops)
    except Exception:
        return [], [], 0.0
    lines: list[str] = []
    boxes: list[OcrBox] = []
    score = 0.0
    for box, rec in zip(chosen, results or []):
        text = str(rec[0])
        lines.append(text)
        try:
            score += float(rec[1])
        except (ValueError, TypeError, IndexError):
            pass
        try:
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
            boxes.append(OcrBox(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys), text))
        except (TypeError, ValueError, IndexError):
            pass
    return lines, boxes, score


def _read_staged(engine, np_img, keep: int, enough=None) -> tuple[OcrRead, float]:  # noqa: ANN001
    """Read the largest ``keep`` boxes first, and the rest only if still needed.

    A strip carries one big brand and twenty lines of small print, and the brand
    is the only part needed to say which medicine it is. Reading four boxes
    instead of twenty is most of the saving available, because detection runs
    once either way.
    """
    dt_boxes = _boxes_of(engine, np_img)
    if dt_boxes is None:
        return OcrRead(), 0.0
    order = _tallest_first(dt_boxes)
    head, tail = order[:keep], order[keep:]

    lines, boxes, score = _recognise(engine, np_img, dt_boxes, head)
    read = OcrRead("\n".join(lines), boxes)
    if not tail or (enough is not None and enough(read.text)):
        print(f"[ocr]   read {len(head)}/{len(order)} boxes - the rest were not needed", flush=True)
        return read, score

    more_lines, more_boxes, more_score = _recognise(engine, np_img, dt_boxes, tail)
    return OcrRead("\n".join(lines + more_lines), boxes + more_boxes), score + more_score


def _read(engine, np_img) -> tuple[OcrRead, float]:  # noqa: ANN001
    """Full OCR of one (already-oriented) image -> (read, total score)."""
    try:
        result, _ = engine(np_img)
    except Exception:
        return OcrRead(), 0.0
    lines: list[str] = []
    boxes: list[OcrBox] = []
    score = 0.0
    for item in (result or []):
        text = str(item[1])
        lines.append(text)
        try:
            score += float(item[2])
        except (ValueError, TypeError, IndexError):
            pass
        try:
            xs = [float(p[0]) for p in item[0]]
            ys = [float(p[1]) for p in item[0]]
            boxes.append(OcrBox(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys), text))
        except (TypeError, ValueError, IndexError):
            pass
    return OcrRead("\n".join(lines), boxes), score


@dataclass
class OcrRun:
    """A single image read, with what it cost. The timings are here because the
    only way to know whether a camera can keep up with a counter is to measure it."""

    read: OcrRead = field(default_factory=OcrRead)
    angle: int = 0
    rotations: int = 0
    prepare_ms: int = 0
    ocr_ms: int = 0
    width: int = 0
    height: int = 0


def _best_read(engine, img, accept=None, keep: int = 0, enough=None, limit: int = 0) -> tuple[OcrRead, int, int]:  # noqa: ANN001
    """Search the rotations for a usable read -> (read, winning angle, rotations tried).

    Stops at the first orientation ``accept`` is happy with; otherwise falls back to
    the best-scoring one, so a hard image is never worse off for having tried.
    """
    global _last_angle
    import numpy as np
    best, best_score, best_angle, reads = OcrRead(), -1.0, 0, 0
    for angle in _angle_order(limit):
        r0 = time.perf_counter()
        arr = np.array(img.rotate(-angle, expand=True) if angle else img)
        read, score = (_read_staged(engine, arr, keep, enough) if keep else _read(engine, arr))
        del arr                       # release the frame before the next rotation
        reads += 1
        print(f"[ocr]   angle {angle:>3}: {time.perf_counter() - r0:4.1f}s  score {score:5.1f}", flush=True)
        if score > best_score:
            best_score, best, best_angle = score, read, angle
        if accept is not None and accept(read.text):
            _last_angle = angle       # this camera's pictures will arrive this way again
            print(f"[ocr]   accepted at angle {angle} - skipping the rest", flush=True)
            return read, angle, reads
    return best, best_angle, reads


def ocr_image(data: bytes, accept=None, max_side: int | None = None,  # noqa: ANN001
              keep: int = 0, enough=None, limit: int = 0, yield_cpu: bool = True) -> OcrRun:
    """Read one photograph — a strip held up to the camera rather than a page.

    Same engine and rotation search as a scanned bill, but a caller who is holding
    up a strip and waiting can trade completeness for speed: ``keep`` reads only
    the largest text unless ``enough`` says more is needed, and ``limit`` caps the
    orientations attempted.
    """
    t0 = time.perf_counter()
    try:
        img = _prepare(data, max_side)
    except Exception:
        return OcrRun()               # unreadable file -> honest empty, never a guess
    run = OcrRun(prepare_ms=int((time.perf_counter() - t0) * 1000), width=img.width, height=img.height)
    engine = _get_engine()
    if engine is None:
        img.close()
        return run
    # Background sweeps yield to the counter; a read someone is waiting on must not.
    if yield_cpu:
        _lower_priority()
    t1 = time.perf_counter()
    run.read, run.angle, run.rotations = _best_read(engine, img, accept, keep, enough, limit)
    run.ocr_ms = int((time.perf_counter() - t1) * 1000)
    img.close()
    print(f"[ocr] image read in {run.ocr_ms}ms using {run.rotations} rotation(s)", flush=True)
    return run


def ocr_pdf(path: str, accept=None) -> OcrRead:  # noqa: ANN001
    """Best-effort read of a scanned/photographed PDF: the text AND where each piece
    sat, so the bill's table can be rebuilt. Empty when OCR is unavailable or reads
    nothing usable.

    ``accept(text)`` — supplied by the parser — answers "is this a whole bill?".
    The first rotation it accepts wins and the remaining rotations are skipped.
    """
    stream = _iter_images(path)
    first = next(stream, None)
    if first is None:
        return OcrRead()          # nothing to OCR -> don't even load the engine
    engine = _get_engine()
    if engine is None:
        return OcrRead()
    _lower_priority()
    t0 = time.perf_counter()
    reads = 0
    pages: list[OcrRead] = []
    for img in itertools.chain([first], stream):
        best, _angle, used = _best_read(engine, img, accept)
        reads += used
        img.close()
        if best.text:
            pages.append(best)
    print(f"[ocr] read in {time.perf_counter() - t0:.1f}s using {reads} rotation(s)", flush=True)
    return OcrRead("\n".join(p.text for p in pages), [b for p in pages for b in p.boxes])
