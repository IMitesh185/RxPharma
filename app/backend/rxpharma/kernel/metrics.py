"""How long commands take, and whether someone is billing right now.

The counter is the one place a customer stands and waits, so its speed is watched:
every command is timed, the counter's recent p95 is compared against its budget,
and background work (reading photos, emailed bills) asks `counter_busy()` before
taking the CPU.
"""
from __future__ import annotations

import threading
import time
from collections import deque

COUNTER_BUDGET_MS = 150.0      # p95 a counter action must stay within
_SAMPLES = 200                 # recent timings kept per command
_BUSY_WINDOW_S = 4.0           # a counter action this recent means someone is billing
_MIN_SAMPLES_TO_JUDGE = 20     # do not cry "slow" off a handful of timings

# Commands a waiting customer feels. A counter scan read (`strip.read`) is marked
# as activity by the API, since it is not a command.
_COUNTER_PREFIXES = ("sale.",)


def is_counter(name: str) -> bool:
    return name.startswith(_COUNTER_PREFIXES)


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round(pct / 100 * len(ordered) + 0.5)) - 1))
    return ordered[index]


class LatencyTracker:
    def __init__(self, clock=time.monotonic) -> None:  # noqa: ANN001
        self._clock = clock
        self._lock = threading.Lock()
        self._by_name: dict[str, deque[float]] = {}
        self._counter: deque[float] = deque(maxlen=_SAMPLES)
        self._last_counter_activity = float("-inf")

    def record(self, name: str, ms: float) -> None:
        with self._lock:
            self._by_name.setdefault(name, deque(maxlen=_SAMPLES)).append(ms)
            if is_counter(name):
                self._counter.append(ms)
                self._last_counter_activity = self._clock()

    def mark_counter_activity(self) -> None:
        with self._lock:
            self._last_counter_activity = self._clock()

    def counter_busy(self) -> bool:
        with self._lock:
            return self._clock() - self._last_counter_activity < _BUSY_WINDOW_S

    def counter_p95(self) -> float | None:
        with self._lock:
            samples = list(self._counter)
        return _percentile(samples, 95) if len(samples) >= _MIN_SAMPLES_TO_JUDGE else None

    def snapshot(self) -> dict:
        with self._lock:
            by_name = {name: list(values) for name, values in self._by_name.items()}
        p95 = self.counter_p95()
        return {
            "budgetMs": COUNTER_BUDGET_MS,
            "counterBusy": self.counter_busy(),
            "counterP95Ms": None if p95 is None else round(p95, 1),
            "counterSlow": p95 is not None and p95 > COUNTER_BUDGET_MS,
            "commands": {
                name: {
                    "count": len(values),
                    "p50Ms": round(_percentile(values, 50), 1),
                    "p95Ms": round(_percentile(values, 95), 1),
                    "maxMs": round(max(values), 1),
                }
                for name, values in sorted(by_name.items()) if values
            },
        }


class GetLatencyQuery:
    """`system.getLatency` — command timings and the counter's health, for the
    owner's notifications and for checking the speed budget on a real shop."""

    name = "system.getLatency"

    def __init__(self, tracker: LatencyTracker) -> None:
        self._tracker = tracker

    def read(self, params: dict, session) -> dict:  # noqa: ANN001
        return self._tracker.snapshot()
