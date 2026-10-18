"""Reading photos and scanned bills without slowing the counter.

Reading is the heaviest thing the backend does: measured on an i5-1245U, a strip
photo takes about 2.4 s of CPU and up to 0.6 GB of memory, and done inside the
backend process it pushed a small counter query from 15 ms to 197 ms at worst. So
reading runs in a worker process of its own (``reading_child.py``):

* one read at a time, the most urgent first - a counter scan (a customer is
  waiting), then receiving, then mat slots, then scanned bills from the mailbox;
* the worker runs below normal priority, and at normal priority only while it reads
  a counter scan;
* background reads (bills) wait while someone is billing;
* the worker exists only on a 64-bit PC with enough memory: a 2 GB PC never reads
  (its phones read for it), and every read first checks there is memory free.

The checks that decide when a read is good enough (``accept`` / ``enough``) query
the database, so they run here: the worker asks, this process answers.

``LocalReader`` reads in-process (tests, development); ``NoReader`` is a PC that does
not read photos.
"""
from __future__ import annotations

import ctypes
import heapq
import importlib.util
import itertools
import os
import pickle
import queue
import struct
import subprocess
import sys
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

COUNTER, RECEIVING, MAT, BILL = 0, 1, 2, 3
PRIORITY_NAMES = {COUNTER: "counter", RECEIVING: "receiving", MAT: "mat", BILL: "bill"}
_TIMEOUT_S = {COUNTER: 60.0, RECEIVING: 90.0, MAT: 120.0, BILL: 600.0}
_START_TIMEOUT_S = 120.0
_MAX_WAITING = 50
_CRASH_WINDOW_S, _CRASH_LIMIT, _PAUSE_S = 300.0, 3, 300.0
_BELOW_NORMAL, _NO_WINDOW = 0x00004000, 0x08000000
_CHILD = Path(__file__).with_name("reading_child.py")


class ReaderUnavailable(RuntimeError):
    """This PC does not read photos (too little memory, 32-bit, or no reader installed)."""


class ReaderBusy(RuntimeError):
    """This read could not be done now (no memory free, too many waiting, too slow, stopped)."""


def memory_mb() -> tuple[float, float]:
    """(total, available) physical memory in MB; (0, 0) when it cannot be told."""
    if os.name == "nt":
        class _Status(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        status = _Status()
        status.dwLength = ctypes.sizeof(_Status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
            return status.ullTotalPhys / 2**20, status.ullAvailPhys / 2**20
        return 0.0, 0.0
    try:
        page = os.sysconf("SC_PAGE_SIZE")
        return os.sysconf("SC_PHYS_PAGES") * page / 2**20, os.sysconf("SC_AVPHYS_PAGES") * page / 2**20
    except (ValueError, OSError, AttributeError):
        return 0.0, 0.0


def _min_total_mb() -> float:
    return float(os.environ.get("RXPHARMA_READER_MIN_RAM_GB", "3.5")) * 1024


def _min_free_mb() -> float:
    return float(os.environ.get("RXPHARMA_READER_MIN_FREE_MB", "700"))


def can_read_here(memory: Callable[[], tuple[float, float]] | None = None, check_memory: bool = True) -> tuple[bool, str]:
    if sys.maxsize <= 2**32:
        return False, "32-bit Windows cannot run the reader"
    if importlib.util.find_spec("rapidocr_onnxruntime") is None:
        return False, "the reader is not installed on this PC"
    total, _ = (memory or memory_mb)()
    if check_memory and total and total < _min_total_mb():
        return False, (f"this PC has {total / 1024:.1f} GB of memory and reading photos needs "
                       f"{_min_total_mb() / 1024:.1f} GB - phones read for it")
    return True, ""


def _run_from(result: dict):  # noqa: ANN202
    from .ocr import OcrBox, OcrRead, OcrRun
    return OcrRun(read=OcrRead(text=result.get("text", ""), boxes=[OcrBox(*b) for b in result.get("boxes", [])]),
                  angle=result.get("angle", 0), rotations=result.get("rotations", 0),
                  prepare_ms=result.get("prepare_ms", 0), ocr_ms=result.get("ocr_ms", 0),
                  width=result.get("width", 0), height=result.get("height", 0))


def _read_from(result: dict):  # noqa: ANN202
    from .ocr import OcrBox, OcrRead
    return OcrRead(text=result.get("text", ""), boxes=[OcrBox(*b) for b in result.get("boxes", [])])


class LocalReader:
    """Reads in this process (tests and development). Options pass through unchanged."""

    mode = "local"
    available = True
    reason = ""

    def read_image(self, data: bytes, *, priority: int = RECEIVING, **options):  # noqa: ANN201, ARG002
        from . import ocr
        return ocr.ocr_image(data, **options)

    def read_pdf(self, path: str, *, accept=None, priority: int = BILL):  # noqa: ANN001, ANN201, ARG002
        from . import ocr
        return ocr.ocr_pdf(path, accept=accept)

    def start(self) -> None:
        from . import ocr
        threading.Thread(target=ocr.warm_up, daemon=True).start()

    def close(self) -> None:
        pass

    def status(self) -> dict:
        return {"mode": self.mode, "available": True, "reason": "", "running": True, "waiting": 0}


class NoReader:
    """A PC that does not read photos. Counter photos are refused with the reason; a
    scanned bill is left for a person (it shows as needing reading)."""

    mode = "off"
    available = False

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def read_image(self, data: bytes, *, priority: int = RECEIVING, **options):  # noqa: ANN201, ARG002
        raise ReaderUnavailable(self.reason)

    def read_pdf(self, path: str, *, accept=None, priority: int = BILL):  # noqa: ANN001, ANN201, ARG002
        from .ocr import OcrRead
        return OcrRead()

    def start(self) -> None:
        pass

    def close(self) -> None:
        pass

    def status(self) -> dict:
        return {"mode": self.mode, "available": False, "reason": self.reason, "running": False, "waiting": 0}


@dataclass(order=True)
class _Job:
    priority: int
    seq: int
    kind: str = field(compare=False)
    args: dict = field(compare=False)
    callbacks: dict = field(compare=False)
    future: Future = field(compare=False)


def _read_exact(stream, n: int) -> bytes:  # noqa: ANN001
    chunks, left = [], n
    while left:
        chunk = stream.read(left)
        if not chunk:
            raise EOFError
        chunks.append(chunk)
        left -= len(chunk)
    return b"".join(chunks)


class WorkerReader:
    """Reads in a separate, low-priority process; one read at a time, most urgent first."""

    mode = "worker"

    def __init__(self, latency=None, *, child_env: dict | None = None, timeouts: dict | None = None,  # noqa: ANN001
                 poll_s: float = 1.0, memory: Callable[[], tuple[float, float]] | None = None,
                 min_free_mb: float | None = None) -> None:
        self._latency = latency
        self._env = {**os.environ, **(child_env or {})}
        self._timeouts = {**_TIMEOUT_S, **(timeouts or {})}
        self._poll = poll_s
        self._memory = memory or (lambda: memory_mb())
        self._min_free = _min_free_mb() if min_free_mb is None else min_free_mb
        self._cv = threading.Condition()
        self._heap: list[_Job] = []
        self._seq = itertools.count(1)
        self._proc: subprocess.Popen | None = None
        self._inbox: queue.Queue = queue.Queue()
        self._closed = False
        self._want_start = False
        self._crashes: list[float] = []
        self._paused_until = 0.0
        self._current: _Job | None = None
        self.available = True
        self.reason = ""
        self.last_error = ""
        self.reads = 0
        threading.Thread(target=self._dispatch, name="rxpharma-reader", daemon=True).start()

    # ---- public ------------------------------------------------------------

    def read_image(self, data: bytes, *, priority: int = RECEIVING, accept=None, enough=None,  # noqa: ANN001, ANN201
                   max_side: int | None = None, keep: int = 0, limit: int = 0, **_ignored):
        args = {"data": data, "max_side": max_side, "keep": keep, "limit": limit,
                "accept": accept is not None, "enough": enough is not None}
        return _run_from(self._submit(priority, "image", args, {"accept": accept, "enough": enough}))

    def read_pdf(self, path: str, *, accept=None, priority: int = BILL):  # noqa: ANN001, ANN201
        return _read_from(self._submit(priority, "pdf", {"path": path, "accept": accept is not None}, {"accept": accept}))

    def start(self) -> None:
        """Start the worker now, so the first read does not pay the model load (~4 s)."""
        with self._cv:
            self._want_start = True
            self._cv.notify_all()

    def close(self) -> None:
        with self._cv:
            self._closed = True
            waiting, self._heap = self._heap, []
            self._cv.notify_all()
        for job in waiting:
            job.future.set_exception(ReaderBusy("the reader is shutting down"))
        self._stop_child(graceful=True)

    def status(self) -> dict:
        proc = self._proc
        with self._cv:
            waiting = len(self._heap)
            current = PRIORITY_NAMES.get(self._current.priority) if self._current else None
        return {"mode": self.mode, "available": self.available, "reason": self.reason,
                "running": proc is not None and proc.poll() is None, "pid": proc.pid if proc else None,
                "waiting": waiting, "reading": current, "reads": self.reads, "lastError": self.last_error}

    # ---- queue -------------------------------------------------------------

    def _submit(self, priority: int, kind: str, args: dict, callbacks: dict) -> dict:
        if not self.available:
            raise ReaderUnavailable(self.reason)
        future: Future = Future()
        with self._cv:
            if self._closed:
                raise ReaderBusy("the reader is shutting down")
            if len(self._heap) >= _MAX_WAITING:
                raise ReaderBusy("too many photos are waiting to be read - try again in a moment")
            heapq.heappush(self._heap, _Job(priority, next(self._seq), kind, args, callbacks, future))
            self._cv.notify_all()
        return future.result()

    def _take(self) -> _Job | str | None:
        with self._cv:
            while not self._closed:
                if self._heap:
                    job = self._heap[0]
                    if job.priority >= BILL and self._latency is not None and self._latency.counter_busy():
                        self._cv.wait(self._poll)            # someone is billing: the bill can wait
                        continue
                    _, free = self._memory()
                    if free and free < self._min_free:
                        if job.priority == COUNTER:
                            heapq.heappop(self._heap)
                            job.future.set_exception(ReaderBusy(
                                "this PC is short of free memory right now - scan with a phone, or try again"))
                            continue
                        self._cv.wait(self._poll * 5)        # background: wait for memory to free up
                        continue
                    return heapq.heappop(self._heap)
                if self._want_start and not self._alive():
                    self._want_start = False
                    return "start"
                self._cv.wait(self._poll)
            return None

    def _dispatch(self) -> None:
        while True:
            job = self._take()
            if job is None:
                return
            if job == "start":
                try:
                    self._ensure_child()
                except Exception as exc:  # noqa: BLE001 - a failed warm-up is retried on the first read
                    self.last_error = str(exc)
                continue
            if not job.future.set_running_or_notify_cancel():
                continue
            self._current = job
            try:
                job.future.set_result(self._run(job))
                self.reads += 1
            except BaseException as exc:  # noqa: BLE001 - every failure reaches the caller
                self.last_error = str(exc)
                job.future.set_exception(exc)
            finally:
                self._current = None

    # ---- the worker process ------------------------------------------------

    def _alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _send(self, message: tuple) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None:
            raise ReaderBusy("the reader is not running")
        data = pickle.dumps(message, protocol=5)
        try:
            proc.stdin.write(struct.pack("<I", len(data)))
            proc.stdin.write(data)
            proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            self._child_died()
            raise ReaderBusy("the reader stopped unexpectedly - try again") from exc

    @staticmethod
    def _pump(proc: subprocess.Popen, inbox: queue.Queue) -> None:
        try:
            while True:
                size = struct.unpack("<I", _read_exact(proc.stdout, 4))[0]
                inbox.put(pickle.loads(_read_exact(proc.stdout, size)))
        except Exception:  # noqa: BLE001 - EOF or a broken pipe: the worker is gone
            inbox.put(("eof",))

    def _ensure_child(self) -> None:
        if self._alive():
            return
        now = time.monotonic()
        if now < self._paused_until:
            raise ReaderBusy("the reader kept stopping, so it is paused for a few minutes")
        creation = (_BELOW_NORMAL | _NO_WINDOW) if os.name == "nt" else 0
        self._inbox = queue.Queue()
        proc = subprocess.Popen([sys.executable, str(_CHILD)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                env=self._env, creationflags=creation)
        self._proc = proc
        threading.Thread(target=self._pump, args=(proc, self._inbox), name="rxpharma-reader-pipe", daemon=True).start()
        deadline = time.monotonic() + _START_TIMEOUT_S
        while True:
            try:
                message = self._inbox.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                self._stop_child()
                raise ReaderBusy("the reader did not start in time")
            if message[0] == "ready":
                if not message[1].get("engine"):
                    self._stop_child(graceful=True)
                    self.available, self.reason = False, "the reader could not load its models on this PC"
                    raise ReaderUnavailable(self.reason)
                return
            if message[0] == "eof":
                self._child_died()
                raise ReaderBusy("the reader could not start")
            if time.monotonic() > deadline:
                self._stop_child()
                raise ReaderBusy("the reader did not start in time")

    def _run(self, job: _Job) -> dict:
        self._ensure_child()
        self._send(("job", job.seq, job.kind, job.args, job.priority == COUNTER))
        deadline = time.monotonic() + self._timeouts[job.priority]
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                self._stop_child()
                raise ReaderBusy("reading took too long and was stopped - try again")
            try:
                message = self._inbox.get(timeout=left)
            except queue.Empty:
                continue
            kind = message[0]
            if kind == "eof":
                self._child_died()
                raise ReaderBusy("the reader stopped unexpectedly - try again")
            if len(message) < 2 or message[1] != job.seq:
                continue
            if kind == "ask":
                check = job.callbacks.get(message[2])
                try:
                    answer = bool(check(message[3])) if check is not None else False
                except Exception:  # noqa: BLE001 - a failing check means "not good enough yet"
                    answer = False
                self._send(("answer", job.seq, answer))
            elif kind == "done":
                return message[2]
            elif kind == "error":
                raise ReaderBusy(f"the reader could not read this: {message[2]}")

    def _child_died(self) -> None:
        now = time.monotonic()
        self._crashes = [t for t in self._crashes if now - t < _CRASH_WINDOW_S] + [now]
        if len(self._crashes) >= _CRASH_LIMIT:
            self._paused_until = now + _PAUSE_S
            self._crashes = []
        self._stop_child()

    def _stop_child(self, graceful: bool = False) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        if graceful and proc.poll() is None and proc.stdin is not None:
            try:
                data = pickle.dumps(("quit",), protocol=5)
                proc.stdin.write(struct.pack("<I", len(data)) + data)
                proc.stdin.flush()
                proc.wait(5)
            except Exception:  # noqa: BLE001
                pass
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                pass
        for stream in (proc.stdin, proc.stdout):
            try:
                if stream is not None:
                    stream.close()
            except OSError:
                pass


def make_reader(mode: str | None, latency=None):  # noqa: ANN001, ANN201
    """The reader for this PC. ``auto`` (default): a worker process when this PC can
    afford one, otherwise none. ``worker`` forces a worker whatever the memory,
    ``local`` reads in-process, ``off`` never reads."""
    mode = (mode or "auto").strip().lower()
    if mode == "local":
        return LocalReader()
    if mode == "off":
        return NoReader("reading photos is switched off on this PC")
    ok, why = can_read_here(check_memory=mode != "worker")
    if not ok:
        return NoReader(why)
    return WorkerReader(latency)


class GetReaderQuery:
    """`system.getReader` — whether this PC reads photos, and what it is doing."""

    name = "system.getReader"

    def __init__(self, reader) -> None:  # noqa: ANN001
        self._reader = reader

    def read(self, params: dict, session) -> dict:  # noqa: ANN001
        return self._reader.status()
