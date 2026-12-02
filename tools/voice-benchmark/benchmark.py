"""Run the offline ASR benchmark and emit local JSON/CSV measurements."""
from __future__ import annotations

import argparse
import csv
import importlib
import json
import re
import statistics
import threading
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import psutil

ROOT = Path(__file__).resolve().parent


def read_wav(path: Path, max_seconds: float) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wav:
        channels, width, rate, frames = (
            wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()
        )
        if channels != 1 or width != 2 or rate != 16000:
            raise ValueError(
                f"Expected mono 16-bit PCM at 16000 Hz; got channels={channels}, "
                f"sample_width={width}, sample_rate={rate}: {path}"
            )
        duration = frames / rate
        if frames == 0 or duration > max_seconds:
            raise ValueError(f"Invalid duration {duration:.2f}s for {path}")
        raw = wav.readframes(frames)
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    return samples, rate


def normalize(text: str) -> list[str]:
    text = re.sub(r"[\W_]+", " ", text.lower(), flags=re.UNICODE)
    return text.split()


def wer(reference: str, hypothesis: str) -> float | None:
    ref, hyp = normalize(reference), normalize(hypothesis)
    if not ref:
        return None
    previous = list(range(len(hyp) + 1))
    for i, token in enumerate(ref, 1):
        current = [i]
        for j, candidate in enumerate(hyp, 1):
            current.append(min(
                current[-1] + 1,
                previous[j] + 1,
                previous[j - 1] + (token != candidate),
            ))
        previous = current
    return previous[-1] / len(ref)


class ProcessMonitor:
    def __init__(self):
        self.process = psutil.Process()
        self.peak_rss = self.process.memory_info().rss
        self.cpu_samples: list[float] = []
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self):
        while not self.stop_event.wait(0.2):
            try:
                self.peak_rss = max(self.peak_rss, self.process.memory_info().rss)
                self.cpu_samples.append(self.process.cpu_percent(None))
            except psutil.Error:
                break

    def start(self):
        self.process.cpu_percent(None)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=1)
        try:
            self.peak_rss = max(self.peak_rss, self.process.memory_info().rss)
        except psutil.Error:
            pass


def percentile(values: list[float], p: float) -> float | None:
    return float(np.percentile(values, p)) if values else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--adapter", choices=["indicconformer", "sravaani"], required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--threads", type=int, choices=[1, 2], default=2)
    parser.add_argument("--max-seconds", type=float, default=10.0)
    args = parser.parse_args()

    manifest_path = args.manifest.resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1:
        raise SystemExit("Unsupported manifest schema_version; expected 1")
    audio_root = (manifest_path.parent / manifest.get("audio_root", "audio")).resolve()
    model_root = ROOT / ".models" / "indicconformer"
    adapter_module = importlib.import_module(f"adapters.{args.adapter}")
    class_name = "IndicConformer" if args.adapter == "indicconformer" else "SraVaani"
    adapter_class = getattr(adapter_module, class_name)

    process = psutil.Process()
    baseline_rss = process.memory_info().rss
    monitor = ProcessMonitor()
    monitor.start()
    recognizers: dict[str, Any] = {}
    load_seconds: dict[str, float] = {}
    rows: list[dict[str, Any]] = []

    try:
        for item in manifest.get("utterances", []):
            row = {
                "id": item.get("id"),
                "language": item.get("language"),
                "scenario": item.get("scenario"),
                "status": "pending",
                "reference": item.get("reference", ""),
                "expected_critical_fields": json.dumps(item.get("expected", {}), ensure_ascii=False),
                "critical_fields_review": "manual_required",
                "hypothesis": "",
                "wer": None,
                "audio_seconds": None,
                "inference_seconds": None,
                "rtf": None,
                "load_seconds": None,
                "process_rss_mb_after": None,
                "error": "",
            }
            try:
                language = item["language"]
                if args.adapter == "indicconformer" and language not in {"hi", "mr"}:
                    row["status"] = "unsupported_language"
                    row["error"] = (
                        "IndicConformer baseline adapter only routes hi/mr; "
                        "use a separate candidate for code-switch/English."
                    )
                    rows.append(row)
                    continue
                if language not in recognizers:
                    started = time.perf_counter()
                    recognizers[language] = adapter_class(model_root, language, args.threads)
                    load_seconds[language] = time.perf_counter() - started
                samples, sample_rate = read_wav(audio_root / item["file"], args.max_seconds)
                duration = len(samples) / sample_rate
                started = time.perf_counter()
                transcript = recognizers[language].transcribe(samples, sample_rate)
                elapsed = time.perf_counter() - started
                row.update({
                    "status": "ok",
                    "hypothesis": transcript,
                    "wer": wer(row["reference"], transcript),
                    "audio_seconds": duration,
                    "inference_seconds": elapsed,
                    "rtf": elapsed / duration,
                    "load_seconds": load_seconds[language],
                })
            except Exception as exc:
                row["status"] = "error"
                row["error"] = f"{type(exc).__name__}: {exc}"
            row["process_rss_mb_after"] = process.memory_info().rss / (1024 * 1024)
            rows.append(row)
    finally:
        monitor.stop()

    results_dir = ROOT / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    successful = [r for r in rows if r["status"] == "ok"]
    latencies = [r["inference_seconds"] for r in successful]
    report = {
        "schema_version": 1,
        "adapter": args.adapter,
        "threads": args.threads,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest": str(manifest_path),
        "baseline_process_rss_mb": baseline_rss / (1024 * 1024),
        "peak_process_rss_mb": monitor.peak_rss / (1024 * 1024),
        "mean_sampled_cpu_percent": statistics.mean(monitor.cpu_samples) if monitor.cpu_samples else None,
        "cold_load_seconds_by_language": load_seconds,
        "warm_latency_p50_seconds": percentile(latencies, 50),
        "warm_latency_p95_seconds": percentile(latencies, 95),
        "successful_utterances": len(successful),
        "unsupported_utterances": sum(r["status"] == "unsupported_language" for r in rows),
        "failed_utterances": sum(r["status"] == "error" for r in rows),
        "results": rows,
        "limitations": [
            "Process RSS is not total system memory or combined Electron/backend memory.",
            "Critical pharmacy fields are exported for manual review; no parser is invoked.",
            "Run on the target i3/4 GB PC with RxPharma open for the release gate.",
            "WER normalization is basic; manually inspect pharmacy-critical fields.",
            "This run does not measure idle CPU after the recognizer is unloaded.",
        ],
    }
    json_path = results_dir / f"results-{stamp}.json"
    csv_path = results_dir / f"results-{stamp}.csv"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if rows:
        with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    print(f"Adapter: {args.adapter}; threads: {args.threads}")
    print(f"OK: {len(successful)} | unsupported: {report['unsupported_utterances']} | errors: {report['failed_utterances']}")
    print(f"Peak benchmark-process RSS: {report['peak_process_rss_mb']:.1f} MB")
    print(f"Warm p50/p95: {report['warm_latency_p50_seconds']} / {report['warm_latency_p95_seconds']} seconds")
    print(f"JSON: {json_path}")
    print(f"CSV:  {csv_path}")
    return 0 if successful else 2


if __name__ == "__main__":
    raise SystemExit(main())
