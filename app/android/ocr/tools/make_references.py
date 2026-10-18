"""Generate the strip images and the PC reference readings for the :ocr parity tests.

Run with the backend's Python (it has rapidocr_onnxruntime, numpy and Pillow):

    app\\backend\\.venv\\Scripts\\python.exe app\\android\\ocr\\tools\\make_references.py

Every image is drawn with Pillow (Windows fonts), saved to
``ocr/src/test/resources/strips/`` and then read back from the saved file exactly
the way the PC reads a strip photo (``rxpharma.contexts.mailbox.ocr._prepare`` +
``RapidOCR(use_angle_cls=False)``): EXIF-upright RGB, long side capped to 2000 px
with Pillow's default filter, then the rotation that makes the text upright, then
the full RapidOCR call on the RGB array. The lines it returns (text, score, box)
go to ``references.json``; the Kotlin reader must reproduce them.

The drawing is deterministic (fixed fonts, fixed noise seeds), so re-running the
script reproduces the same files.
"""
from __future__ import annotations

import io
import json
import time
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "src" / "test" / "resources" / "strips"
FONTS = Path(r"C:\Windows\Fonts")
MAX_SIDE = 2000  # receiving/reader.py: _STRIP_MAX_SIDE

BOLD = str(FONTS / "arialbd.ttf")
REGULAR = str(FONTS / "arial.ttf")
MONO = str(FONTS / "consola.ttf")

DOLO = [
    # (text, font, size px, colour, x, y)
    ("DOLO-650", BOLD, 170, (178, 24, 36), 90, 40),
    ("Paracetamol Tablets IP 650 mg", REGULAR, 64, (25, 25, 30), 95, 250),
    ("B.No. DL650A12  MFG. 05/2026", MONO, 60, (20, 20, 20), 95, 360),
    ("EXP. 04/2028  M.R.P. Rs.33.60", MONO, 60, (20, 20, 20), 95, 450),
    ("Incl. of all taxes 15 Tablets", REGULAR, 56, (25, 25, 30), 95, 560),
    ("Mfd. by: Micro Labs Ltd, Bengaluru", REGULAR, 52, (25, 25, 30), 95, 660),
]

AZITHRAL = [
    ("AZITHRAL 500", BOLD, 190, (20, 60, 150), 110, 50),
    ("Azithromycin Tablets IP 500 mg", REGULAR, 80, (30, 30, 35), 115, 300),
    ("B.No. AZ5001", MONO, 78, (15, 15, 15), 115, 440),
    ("EXP. 12/2027", MONO, 78, (15, 15, 15), 1000, 440),
    ("M.R.P. Rs.119.50", MONO, 78, (15, 15, 15), 115, 560),
    ("3 Tablets  Alembic Pharmaceuticals Ltd", REGULAR, 66, (30, 30, 35), 115, 700),
]


def draw_strip(size, lines, background, scale=1.0) -> Image.Image:
    img = Image.new("RGB", size, background)
    d = ImageDraw.Draw(img)
    for text, font, px, colour, x, y in lines:
        f = ImageFont.truetype(font, int(round(px * scale)))
        d.text((int(round(x * scale)), int(round(y * scale))), text, font=f, fill=colour)
    return img


def foil(size, seed) -> Image.Image:
    """A grey, slightly mottled foil-like background with mild grain."""
    w, h = size
    rng = np.random.RandomState(seed)
    base = np.empty((h, w, 3), np.float32)
    base[:] = (186, 189, 194)
    # broad brushed-metal streaks
    streak = rng.normal(0, 6, (1, w)).astype(np.float32)
    streak = np.repeat(streak, h, axis=0)
    streak = np.asarray(Image.fromarray(np.clip(streak + 128, 0, 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(3)), np.float32) - 128
    base += streak[:, :, None]
    base += rng.normal(0, 3.0, (h, w, 1)).astype(np.float32)  # grain
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))


def soft_dolo() -> Image.Image:
    size = (1200, 500)
    bg = foil(size, seed=7)
    ink = draw_strip(size, DOLO, (255, 255, 255), scale=0.6)
    # ink coverage -> lower-contrast dark grey print on the foil
    a = 1.0 - np.asarray(ink.convert("L"), np.float32) / 255.0
    colour = np.array([62, 60, 72], np.float32)
    out = np.asarray(bg, np.float32) * (1 - a[:, :, None] * 0.85) + colour * (a[:, :, None] * 0.85)
    img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    return img.filter(ImageFilter.GaussianBlur(0.9))


def save(img: Image.Image, name: str) -> Path:
    path = OUT / name
    if name.endswith(".jpg"):
        img.save(path, "JPEG", quality=90, subsampling=0)  # 4:4:4: no chroma upsampling to differ on
    else:
        img.save(path, "PNG", optimize=True)
    return path


def prepare(path: Path) -> Image.Image:
    """mailbox.ocr._prepare with the strip cap (receiving.reader._STRIP_MAX_SIDE)."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(path.read_bytes()))).convert("RGB")
    if max(img.size) > MAX_SIDE:
        scale = MAX_SIDE / max(img.size)
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))))
    return img


def rgb_crc(img: Image.Image) -> int:
    return zlib.crc32(np.asarray(img.convert("RGB"), np.uint8).tobytes()) & 0xFFFFFFFF


def to_input(pt, rotation, read_w, read_h, sx, sy):
    """A point of the upright (read) frame -> the stored file's pixel frame.

    ``rotation`` is how far the upright strip was turned clockwise to make the
    file. Points are pixel indices (rapidocr clips boxes to [0, w-1])."""
    x, y = pt
    if rotation == 90:      # upright (W x H) -> file (H x W): (x, y) -> (H-1-y, x)
        x, y = read_h - 1 - y, x
    elif rotation == 180:
        x, y = read_w - 1 - x, read_h - 1 - y
    elif rotation == 270:
        x, y = y, read_w - 1 - x
    return [x * sx, y * sy]


def main() -> None:
    from rapidocr_onnxruntime import RapidOCR
    import cv2
    import onnxruntime
    import PIL

    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*"):
        old.unlink()

    upright = draw_strip((2000, 800), DOLO, (246, 245, 240))
    azithral = draw_strip((2600, 1040), AZITHRAL, (238, 242, 248))

    images = [
        # (file name, image, clockwise rotation applied to the upright strip)
        ("dolo_upright.png", upright, 0),
        ("dolo_rot90.png", upright.rotate(-90, expand=True), 90),
        ("dolo_rot180.png", upright.rotate(180, expand=True), 180),
        ("dolo_rot270.png", upright.rotate(-270, expand=True), 270),
        ("dolo_soft.jpg", soft_dolo(), 0),
        ("azithral_large.png", azithral, 0),
        ("azithral_large_rot270.png", azithral.rotate(-270, expand=True), 270),
    ]

    engine = RapidOCR(use_angle_cls=False)
    refs = []
    for name, img, rotation in images:
        path = save(img, name)
        stored = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        prepared = prepare(path)                       # capped, still as stored
        upright_img = prepared.rotate(rotation, expand=True) if rotation else prepared
        arr = np.array(upright_img)
        t0 = time.perf_counter()
        result, elapse = engine(arr)
        total_ms = (time.perf_counter() - t0) * 1000
        read_w, read_h = upright_img.size
        sx = stored.width / prepared.width
        sy = stored.height / prepared.height
        lines = []
        for box, text, score in result or []:
            lines.append({
                "text": text,
                "score": float(score),
                "box": [[float(x), float(y)] for x, y in box],
                "boxInput": [to_input(p, rotation, read_w, read_h, sx, sy) for p in box],
            })
        refs.append({
            "file": name,
            "rotation": rotation,
            "expectedAngle": (360 - rotation) % 360,
            "width": stored.width,
            "height": stored.height,
            "readWidth": read_w,
            "readHeight": read_h,
            "rgbCrc32": rgb_crc(stored),
            "pythonMs": {
                "detect": round(elapse[0] * 1000, 1) if elapse else None,
                "recognise": round(elapse[2] * 1000, 1) if elapse else None,
                "total": round(total_ms, 1),
            },
            "lines": lines,
        })
        print(f"{name:28s} {stored.width}x{stored.height} -> {len(lines)} lines, {total_ms:.0f} ms")
        for ln in lines:
            print(f"    {ln['score']:.4f}  {ln['text']}")

    doc = {
        "generator": "ocr/tools/make_references.py",
        "engine": "rapidocr_onnxruntime 1.2.3, RapidOCR(use_angle_cls=False)",
        "versions": {
            "opencv": cv2.__version__,
            "onnxruntime": onnxruntime.__version__,
            "pillow": PIL.__version__,
            "numpy": np.__version__,
        },
        "maxSide": MAX_SIDE,
        "note": "box = points in the upright, capped frame the PC read; boxInput = the same points "
                "in the stored file's pixel frame (what StripReader reports)",
        "images": refs,
    }
    (OUT / "references.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    total = sum(p.stat().st_size for p in OUT.glob("*"))
    print(f"wrote {len(refs)} references, resources total {total / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
