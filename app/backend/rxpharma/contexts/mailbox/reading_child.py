"""The reading worker's own process: loads the OCR engine once and reads one image or
scanned bill at a time for the backend (``reading.py``).

Started as a plain script, so the backend package (and its database code) is never
imported here: only ``ocr.py`` is loaded, by path. Messages are length-prefixed
pickles of plain values over stdin/stdout; anything else written to stdout (the
engine's own logs) goes to stderr instead, so it cannot corrupt the conversation.

The early-stopping checks (``accept`` / ``enough``) need the shop's database, so the
worker asks the backend and waits for the answer.
"""
from __future__ import annotations

import importlib.util
import json
import os
import pickle
import struct
import sys
import time
from pathlib import Path

_BELOW_NORMAL, _NORMAL = 0x00004000, 0x00000020


def _read_exact(stream, n: int) -> bytes:  # noqa: ANN001
    chunks, left = [], n
    while left:
        chunk = stream.read(left)
        if not chunk:
            raise EOFError
        chunks.append(chunk)
        left -= len(chunk)
    return b"".join(chunks)


class _Channel:
    def __init__(self, inp, out) -> None:  # noqa: ANN001
        self._in, self._out = inp, out

    def send(self, message: tuple) -> None:
        data = pickle.dumps(message, protocol=5)
        self._out.write(struct.pack("<I", len(data)))
        self._out.write(data)
        self._out.flush()

    def recv(self) -> tuple:
        size = struct.unpack("<I", _read_exact(self._in, 4))[0]
        return pickle.loads(_read_exact(self._in, size))


def _set_priority(urgent: bool) -> None:
    """Normal priority while a customer waits on this read, below normal otherwise."""
    if os.name != "nt":
        return
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.SetPriorityClass(k32.GetCurrentProcess(), _NORMAL if urgent else _BELOW_NORMAL)
    except Exception:  # noqa: BLE001 - best effort
        pass


def _load_ocr():  # noqa: ANN202
    path = Path(__file__).with_name("ocr.py")
    spec = importlib.util.spec_from_file_location("rxpharma_reader_ocr", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module          # dataclasses resolve their module while being defined
    spec.loader.exec_module(module)
    return module


def _read_dict(read) -> dict:  # noqa: ANN001
    return {"text": read.text, "boxes": [(b.x, b.y, b.w, b.h, b.text) for b in read.boxes]}


def _fake_read(args: dict, ask) -> dict:  # noqa: ANN001
    """Test stand-in for the engine: the image bytes are a JSON script."""
    script = json.loads(args["data"].decode("utf-8")) if args.get("data") else {"texts": [""]}
    time.sleep(float(script.get("sleep", 0)))
    if script.get("crash"):
        os._exit(3)
    texts = script.get("texts") or [""]
    chosen = texts[-1]
    for i, text in enumerate(texts):
        if args.get("accept") and ask("accept", text):
            chosen = text
            break
    return {"text": chosen, "boxes": [], "angle": 0, "rotations": i + 1, "prepare_ms": 0,
            "ocr_ms": int(float(script.get("sleep", 0)) * 1000), "width": 1, "height": 1, "pid": os.getpid()}


def main() -> None:
    channel = _Channel(sys.stdin.buffer, os.fdopen(os.dup(sys.stdout.fileno()), "wb"))
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())   # stray prints (and native logs) go to stderr
    sys.stdout = sys.stderr
    fake = os.environ.get("RXPHARMA_READER_FAKE") == "1"
    _set_priority(False)
    ocr = None
    if fake:
        engine = True
    else:
        ocr = _load_ocr()
        engine = ocr._get_engine() is not None       # load the models now, not on the first read
    channel.send(("ready", {"engine": engine, "pid": os.getpid()}))

    while True:
        try:
            message = channel.recv()
        except EOFError:
            return                                    # the backend went away: so do we
        if message[0] == "quit":
            return
        if message[0] != "job":
            continue
        _, job_id, kind, args, urgent = message

        def ask(which: str, text: str, _job=job_id) -> bool:
            channel.send(("ask", _job, which, text))
            while True:
                reply = channel.recv()
                if reply[0] == "quit":
                    sys.exit(0)
                if reply[0] == "answer" and reply[1] == _job:
                    return bool(reply[2])

        _set_priority(urgent)
        try:
            if fake:
                result = _fake_read(args, ask)
            elif kind == "image":
                run = ocr.ocr_image(
                    args["data"],
                    accept=(lambda text: ask("accept", text)) if args.get("accept") else None,
                    enough=(lambda text: ask("enough", text)) if args.get("enough") else None,
                    max_side=args.get("max_side"), keep=args.get("keep", 0), limit=args.get("limit", 0),
                    yield_cpu=False,
                )
                result = {**_read_dict(run.read), "angle": run.angle, "rotations": run.rotations,
                          "prepare_ms": run.prepare_ms, "ocr_ms": run.ocr_ms, "width": run.width, "height": run.height}
            elif kind == "pdf":
                result = _read_dict(ocr.ocr_pdf(args["path"],
                                                accept=(lambda text: ask("accept", text)) if args.get("accept") else None))
            else:
                raise ValueError(f"unknown job kind {kind}")
            channel.send(("done", job_id, result))
        except Exception as exc:  # noqa: BLE001 - reported to the backend, never fatal here
            channel.send(("error", job_id, f"{type(exc).__name__}: {exc}"))
        finally:
            _set_priority(False)


if __name__ == "__main__":
    main()
