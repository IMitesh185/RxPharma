"""The marker mat: a printed sheet with four ArUco corner markers and numbered slots.

Strips are laid one per slot, one per bill line, and the whole sheet is photographed
once. The four markers give the exact position of the sheet in the photo, so one
homography straightens every slot and each slot is cut from the *full-resolution*
photo - nothing is shrunk before it is read. "Rescan slot 4" is then just "read slot 4
of a new photograph".

Geometry (millimetres, origin top-left of the sheet, x right, y down). Markers are
20 mm squares whose outer edge is 10 mm from the sheet edges; the slot area is the sheet
between 10 mm of the sides and 34 mm of the top and bottom (clear of the markers), cut
into equal cells numbered row by row from 1 at the top left. The Android app carries
the same constants (``MatLayouts``).

Everything here is pure image work: no database, no network.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import cv2
import numpy as np

MARKER_MM = 20.0
MARGIN_MM = 10.0
BAND_MM = 34.0                 # top and bottom bands kept clear for markers, title, scale bar
DETECT_SIDE = 2400             # photos are searched for markers at this long side, not at 48 MP
MAX_PX_PER_MM = 14.0           # slot crops are never cut finer than this
TEXT_MM = 2.0                  # the overprint of a strip is about 2 mm tall
TEXT_PX_FLOOR = 20.0           # below this the reader is guessing; 30 px is comfortable
TEXT_PX_GOOD = 30.0
MAX_SKEW = 1.35                # farthest/nearest marker size ratio before the shot is "too tilted"
SLOT_INSET_MM = 3.0            # kept off the slot edge so the printed outline is not read as print
_DICT = cv2.aruco.DICT_4X4_50


@dataclass(frozen=True)
class MatLayout:
    name: str
    label: str
    width_mm: float
    height_mm: float
    cols: int
    rows: int
    marker_ids: tuple[int, int, int, int]      # top-left, top-right, bottom-right, bottom-left

    @property
    def slots(self) -> int:
        return self.cols * self.rows

    def view(self) -> dict:
        return {"name": self.name, "label": self.label, "slots": self.slots, "widthMm": self.width_mm,
                "heightMm": self.height_mm, "cols": self.cols, "rows": self.rows,
                "markerIds": list(self.marker_ids)}


LAYOUTS: dict[str, MatLayout] = {
    "a4-6": MatLayout("a4-6", "A4 landscape - 6 strips", 297.0, 210.0, 2, 3, (0, 1, 2, 3)),
    "a3-20": MatLayout("a3-20", "A3 landscape - 20 strips (testing)", 420.0, 297.0, 5, 4, (4, 5, 6, 7)),
}


def get_layout(name: str) -> MatLayout | None:
    return LAYOUTS.get(name)


def marker_corners_mm(layout: MatLayout) -> dict[int, np.ndarray]:
    """Each marker's four corners (top-left, top-right, bottom-right, bottom-left as the
    marker reads upright) on the sheet, in mm."""
    w, h, m, s = layout.width_mm, layout.height_mm, MARGIN_MM, MARKER_MM
    origins = [(m, m), (w - m - s, m), (w - m - s, h - m - s), (m, h - m - s)]
    out = {}
    for marker_id, (x, y) in zip(layout.marker_ids, origins):
        out[marker_id] = np.array([[x, y], [x + s, y], [x + s, y + s], [x, y + s]], dtype=np.float64)
    return out


def slot_rect_mm(layout: MatLayout, slot: int) -> tuple[float, float, float, float]:
    if not 1 <= slot <= layout.slots:
        raise ValueError(f"slot must be 1..{layout.slots}")
    area_w = layout.width_mm - 2 * MARGIN_MM
    area_h = layout.height_mm - 2 * BAND_MM
    cw, ch = area_w / layout.cols, area_h / layout.rows
    row, col = divmod(slot - 1, layout.cols)
    x0, y0 = MARGIN_MM + col * cw, BAND_MM + row * ch
    return x0, y0, x0 + cw, y0 + ch


def _dictionary():  # noqa: ANN202
    return cv2.aruco.getPredefinedDictionary(_DICT)


# -- printing ---------------------------------------------------------------------

def render_mat(layout: MatLayout, dpi: int = 300) -> np.ndarray:
    """The sheet as a grayscale image at true scale (``dpi`` pixels per inch)."""
    px = dpi / 25.4
    sheet = np.full((round(layout.height_mm * px), round(layout.width_mm * px)), 255, dtype=np.uint8)
    dictionary = _dictionary()
    side = round(MARKER_MM * px)
    for marker_id, corners in marker_corners_mm(layout).items():
        img = cv2.aruco.generateImageMarker(dictionary, marker_id, side)
        x, y = round(corners[0][0] * px), round(corners[0][1] * px)
        sheet[y:y + side, x:x + side] = img
    thick = max(2, round(0.5 * px))
    for slot in range(1, layout.slots + 1):
        x0, y0, x1, y1 = (round(v * px) for v in slot_rect_mm(layout, slot))
        cv2.rectangle(sheet, (x0, y0), (x1, y1), 120, thick, cv2.LINE_8)
        cv2.putText(sheet, str(slot), (x0 + round(2 * px), y0 + round(8 * px)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.0125 * px * 1.0 + 0.2, 90, max(2, round(0.45 * px)), cv2.LINE_AA)
    cv2.putText(sheet, f"RxPharma strip mat {layout.name}  -  one strip per box, print on 100% (Actual size)",
                (round((MARGIN_MM + MARKER_MM + 6) * px), round((MARGIN_MM + 8) * px)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.006 * px + 0.3, 60, max(2, round(0.35 * px)), cv2.LINE_AA)
    # a 100 mm bar to check the printed scale with a ruler
    bar_y = round((MARGIN_MM + 20) * px)
    bar_x = round((MARGIN_MM + MARKER_MM + 6) * px)
    cv2.line(sheet, (bar_x, bar_y), (bar_x + round(100 * px), bar_y), 0, thick)
    for tick in range(0, 101, 10):
        x = bar_x + round(tick * px)
        cv2.line(sheet, (x, bar_y - round(1.5 * px)), (x, bar_y + round(1.5 * px)), 0, thick)
    cv2.putText(sheet, "100 mm", (bar_x + round(104 * px), bar_y + round(2 * px)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.005 * px + 0.2, 60, max(2, round(0.3 * px)), cv2.LINE_AA)
    return sheet


def mat_file(layout: MatLayout, fmt: str = "pdf", dpi: int = 300) -> bytes:
    """The printable sheet as PDF (page = the sheet, true scale) or PNG."""
    from PIL import Image
    image = Image.fromarray(render_mat(layout, dpi))
    out = io.BytesIO()
    if fmt == "pdf":
        image.save(out, format="PDF", resolution=float(dpi))
    else:
        image.save(out, format="PNG", dpi=(dpi, dpi))
    return out.getvalue()


# -- reading a photograph of the mat -------------------------------------------------

@dataclass
class Rectified:
    layout: MatLayout
    to_mm: np.ndarray                     # homography: photo pixels -> sheet mm
    px_per_mm: float                      # slot crops are cut at this scale (capped)
    seen_px_per_mm: float                 # what the photo actually has at the markers
    found: list[int]
    skew: float
    error_mm: float
    warnings: list[str] = field(default_factory=list)

    @property
    def text_px(self) -> float:
        return round(self.seen_px_per_mm * TEXT_MM, 1)


class MatNotFound(ValueError):
    """The corner markers could not be found well enough to place the sheet."""

    def __init__(self, message: str, found: list[int]) -> None:
        super().__init__(message)
        self.found = found


def decode_image(data: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise MatNotFound("the photo could not be opened", [])
    return image


def detect_markers(image: np.ndarray) -> dict[int, np.ndarray]:
    """Known mat markers in a photo: id -> its four corners in photo pixels."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    scale = min(1.0, DETECT_SIDE / max(gray.shape[:2]))
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1.0 else gray
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(_dictionary(), params)
    corners, ids, _ = detector.detectMarkers(small)
    known = {i for layout in LAYOUTS.values() for i in layout.marker_ids}
    found: dict[int, np.ndarray] = {}
    for quad, raw_id in zip(corners, ids if ids is not None else []):
        marker_id = int(np.asarray(raw_id).reshape(-1)[0])
        if marker_id in known:
            found[marker_id] = np.asarray(quad).reshape(4, 2).astype(np.float64) / scale
    return found


def pick_layout(found: dict[int, np.ndarray], wanted: str | None = None) -> MatLayout | None:
    """The layout whose markers are in the photo (the one asked for, if it is there)."""
    best, best_count = None, 0
    for layout in LAYOUTS.values():
        count = sum(1 for i in layout.marker_ids if i in found)
        if count > best_count or (count == best_count and layout.name == wanted):
            best, best_count = layout, count
    return best if best_count >= 1 else None


def rectify(image: np.ndarray, wanted: str | None = None) -> Rectified:
    found = detect_markers(image)
    layout = pick_layout(found, wanted)
    seen = sorted(found)
    if layout is None:
        raise MatNotFound("No corner markers found - fit the whole sheet in the frame and keep the markers clear.", seen)
    mine = [i for i in layout.marker_ids if i in found]
    if wanted and wanted in LAYOUTS and layout.name != wanted:
        raise MatNotFound(f"This is the {layout.name} mat, not {wanted}.", seen)
    if len(mine) < 3:
        missing = [i for i in layout.marker_ids if i not in found]
        raise MatNotFound(f"Only {len(mine)} of 4 corner markers are visible (missing {missing}). "
                          "Fit the whole sheet in the frame and avoid glare on the corners.", seen)
    ref = marker_corners_mm(layout)
    src = np.concatenate([found[i] for i in mine])
    dst = np.concatenate([ref[i] for i in mine])
    to_mm, _ = cv2.findHomography(src, dst, 0)
    if to_mm is None:
        raise MatNotFound("The markers could not be placed - retake the photo flatter.", seen)
    back = cv2.perspectiveTransform(src.reshape(-1, 1, 2), to_mm).reshape(-1, 2)
    error = float(np.mean(np.linalg.norm(back - dst, axis=1)))
    sides = [float(np.mean([np.linalg.norm(found[i][k] - found[i][(k + 1) % 4]) for k in range(4)])) for i in mine]
    seen_px = float(np.mean(sides)) / MARKER_MM
    skew = max(sides) / max(min(sides), 1e-6)
    warnings: list[str] = []
    if len(mine) == 3:
        warnings.append("Only 3 of 4 markers are visible; the fourth corner is estimated.")
    if seen_px * TEXT_MM < TEXT_PX_FLOOR:
        warnings.append(f"Too far: text is about {seen_px * TEXT_MM:.0f} px tall (need {TEXT_PX_FLOOR:.0f}, "
                        f"{TEXT_PX_GOOD:.0f} is comfortable). Move closer or use fewer strips per photo.")
    elif seen_px * TEXT_MM < TEXT_PX_GOOD:
        warnings.append(f"Text is only about {seen_px * TEXT_MM:.0f} px tall; closer is safer.")
    if skew > MAX_SKEW:
        warnings.append("The phone is tilted; hold it flat above the sheet.")
    if error > 1.5:
        warnings.append("The sheet looks bent or the markers are blurred; flatten it and retake.")
    return Rectified(layout=layout, to_mm=to_mm, px_per_mm=min(seen_px, MAX_PX_PER_MM), seen_px_per_mm=seen_px,
                     found=seen, skew=round(skew, 2), error_mm=round(error, 2), warnings=warnings)


@dataclass
class SlotCrop:
    slot: int
    image: np.ndarray
    occupied: bool


def slot_crop(image: np.ndarray, rect: Rectified, slot: int) -> SlotCrop:
    """One slot, straightened and cut from the full-resolution photo."""
    x0, y0, x1, y1 = slot_rect_mm(rect.layout, slot)
    x0, y0, x1, y1 = x0 + SLOT_INSET_MM, y0 + SLOT_INSET_MM, x1 - SLOT_INSET_MM, y1 - SLOT_INSET_MM
    s = rect.px_per_mm
    to_crop = np.array([[s, 0, -x0 * s], [0, s, -y0 * s], [0, 0, 1]], dtype=np.float64) @ rect.to_mm
    size = (max(1, round((x1 - x0) * s)), max(1, round((y1 - y0) * s)))
    crop = cv2.warpPerspective(image, to_crop, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return SlotCrop(slot=slot, image=crop, occupied=is_occupied(crop, s))


def is_occupied(crop: np.ndarray, px_per_mm: float) -> bool:
    """Is there a strip in the slot? Bare paper is flat white; foil and print are not."""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    gray = gray.copy()
    label = round(16 * px_per_mm)                  # the printed slot number, top left
    gray[:label, :label] = int(np.median(gray))
    blurred = cv2.GaussianBlur(gray, (0, 0), max(1.0, px_per_mm * 0.25))
    edges = cv2.Canny(blurred, 40, 120)
    edge_share = float(np.count_nonzero(edges)) / edges.size
    # leaning towards "occupied": a bare slot called occupied only costs a failed read, an
    # occupied slot called bare would silently skip a strip
    return edge_share > 0.003 or float(gray.std()) > 18.0


def encode_jpeg(image: np.ndarray, quality: int = 92) -> bytes:
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("could not encode the crop")
    return buf.tobytes()
