"""Run isolated ASR comparisons and capture process, system, and storage metrics."""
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
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0, rate


def normalize(text: str) -> list[str]:
    return re.sub(r"[\W_]+", " ", text.lower(), flags=re.UNICODE).split()


def edit_distance(reference: list[str], hypothesis: list[str]) -> int:
    previous = list(range(len(hypothesis) + 1))
    for i, token in enumerate(reference, 1):
        current = [i]
        for j, candidate in enumerate(hypothesis, 1):
            current.append(min(
                current[-1] + 1,
                previous[j] + 1,
                previous[j - 1] + (token != candidate),
            ))
        previous = current
    return previous[-1]


def wer(reference: str, hypothesis: str) -> float | None:
    ref, hyp = normalize(reference), normalize(hypothesis)
    return edit_distance(ref, hyp) / len(ref) if ref else None


def cer(reference: str, hypothesis: str) -> float | None:
    ref = "".join(normalize(reference))
    hyp = "".join(normalize(hypothesis))
    return edit_distance(list(ref), list(hyp)) / len(ref) if ref else None


def folder_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def database_footprint(db_path: Path | None) -> dict[str, Any]:
    if db_path is None:
        return {
            "provided": False,
            "database_path": None,
            "database_bytes": None,
            "wal_bytes": None,
            "shm_bytes": None,
            "total_bytes": None,
            "note": "No database path supplied; DB metrics are not applicable to this isolated run.",
        }
    candidates = {
        "database_bytes": db_path,
        "wal_bytes": Path(str(db_path) + "-wal"),
        "shm_bytes": Path(str(db_path) + "-shm"),
    }
    sizes = {
        key: path.stat().st_size if path.is_file() else 0
        for key, path in candidates.items()
    }
    return {
        "provided": True,
        "database_path": str(db_path),
        **sizes,
        "total_bytes": sum(sizes.values()),
        "note": "Read-only file-size snapshot; benchmark does not open or modify the database.",
    }


class ProcessMonitor:
    """Samples benchmark descendants and optional RxPharma process trees."""
    def __init__(self, watch_pids: list[int] | None = None):
        self.root = psutil.Process()
        self.watch_pids = watch_pids or []
        self.peak_tree_rss = 0
        self.peak_tree_uss = 0
        self.peak_watched_rss = 0
        self.peak_combined_rss = 0
        self.cpu_samples: list[float] = []
        self.system_available_samples: list[int] = []
        self.system_percent_samples: list[float] = []
        self.swap_used_samples: list[int] = []
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self):
        while not self.stop_event.wait(0.1):
            try:
                benchmark_processes = [self.root, *self.root.children(recursive=True)]
                watched_processes = []
                for pid in self.watch_pids:
                    try:
                        watched_root = psutil.Process(pid)
                        watched_processes.extend([watched_root, *watched_root.children(recursive=True)])
                    except psutil.Error:
                        continue
                benchmark_rss = sum(
                    proc.memory_info().rss for proc in benchmark_processes if proc.is_running()
                )
                watched_rss = sum(
                    proc.memory_info().rss for proc in watched_processes if proc.is_running()
                )
                unique = {proc.pid: proc for proc in benchmark_processes + watched_processes}
                rss = uss = cpu = 0.0
                for proc in unique.values():
                    try:
                        rss += proc.memory_info().rss
                        try:
                            uss += proc.memory_full_info().uss
                        except (psutil.Error, AttributeError):
                            pass
                        cpu += proc.cpu_percent(None)
                    except psutil.Error:
                        continue
                self.peak_tree_rss = max(self.peak_tree_rss, int(benchmark_rss))
                self.peak_watched_rss = max(self.peak_watched_rss, int(watched_rss))
                self.peak_combined_rss = max(self.peak_combined_rss, int(rss))
                self.peak_tree_uss = max(self.peak_tree_uss, int(uss))
                self.cpu_samples.append(cpu)
                vm = psutil.virtual_memory()
                self.system_available_samples.append(vm.available)
                self.system_percent_samples.append(vm.percent)
                self.swap_used_samples.append(psutil.swap_memory().used)
            except psutil.Error:
                continue

    def start(self):
        self.root.cpu_percent(None)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=2)


def percentile(values: list[float], p: float) -> float | None:
    return float(np.percentile(values, p)) if values else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--adapter", choices=["indicconformer", "whisper_cpp", "sherpa_whisper"], required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--threads", type=int, choices=[1, 2, 4], default=2)
    parser.add_argument("--max-seconds", type=float, default=10.0)
    parser.add_argument(
        "--whisper-model", type=Path,
        help="Optional GGML model path; defaults to .models/whisper.cpp/ggml-small-q5_1.bin.",
    )
    parser.add_argument(
        "--sherpa-whisper-dir", type=Path,
        help="Optional Sherpa ONNX Whisper directory; defaults to .models/sherpa-onnx-whisper.",
    )
    parser.add_argument(
        "--db-path", type=Path,
        help="Optional existing RxPharma SQLite DB path; only DB/WAL/SHM file sizes are read.",
    )
    parser.add_argument(
        "--watch-pid", type=int, action="append", default=[],
        help="Optional RxPharma/Electron/backend PID to include; repeat for multiple PIDs. Descendants are included.",
    )
    args = parser.parse_args()

    manifest_path = args.manifest.resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1:
        raise SystemExit("Unsupported manifest schema_version; expected 1")
    audio_root = (manifest_path.parent / manifest.get("audio_root", "audio")).resolve()
    if args.adapter == "indicconformer":
        model_root = ROOT / ".models" / "indicconformer"
        module_name = "adapters.indicconformer"
        class_name = "IndicConformer"
    elif args.adapter == "sherpa_whisper":
        model_root = (args.sherpa_whisper_dir or (ROOT / ".models" / "sherpa-onnx-whisper")).resolve()
        module_name = "adapters.sherpa_whisper"
        class_name = "SherpaWhisper"
    else:
        model_root = ROOT / ".models" / "whisper.cpp"
        module_name = "adapters.whisper_cpp"
        class_name = "WhisperCpp"
    adapter_class = getattr(importlib.import_module(module_name), class_name)

    whisper_model = args.whisper_model or (ROOT / ".models" / "whisper.cpp" / "ggml-small-q5_1.bin")
    if args.adapter == "whisper_cpp" and not whisper_model.is_file():
        raise SystemExit(
            f"Whisper model not found: {whisper_model}. "
            "Download it with download_models.py --candidate whisper."
        )
    if args.adapter == "sherpa_whisper" and not model_root.is_dir():
        raise SystemExit(f"Sherpa Whisper model directory not found: {model_root}.")

    db_metrics_before = database_footprint(args.db_path.resolve() if args.db_path else None)
    baseline_system = psutil.virtual_memory()
    baseline_process_rss = psutil.Process().memory_info().rss
    monitor = ProcessMonitor(args.watch_pid)
    monitor.start()
    recognizers: dict[str, Any] = {}
    adapter_init_seconds: dict[str, float] = {}
    rows: list[dict[str, Any]] = []
    model_file_bytes = folder_bytes(model_root)
    if args.adapter == "whisper_cpp":
        if whisper_model.is_file() and model_root.resolve() not in whisper_model.resolve().parents:
            model_file_bytes += whisper_model.stat().st_size

    try:
        for item in manifest.get("utterances", []):
            row = {
                "id": item.get("id"),
                "language": item.get("language"),
                "scenario": item.get("scenario"),
                "switch_pattern": json.dumps(item.get("switch_pattern", []), ensure_ascii=False),
                "reference_segments": json.dumps(item.get("reference_segments", []), ensure_ascii=False),
                "status": "pending",
                "reference": item.get("reference", ""),
                "expected_critical_fields": json.dumps(item.get("expected", {}), ensure_ascii=False),
                "critical_fields_review": "manual_required",
                "hypothesis": "",
                "wer": None,
                "cer": None,
                "audio_seconds": None,
                "inference_seconds": None,
                "rtf": None,
                "adapter_init_seconds": None,
                "process_rss_mb_after": None,
                "system_available_mb_after": None,
                "error": "",
            }
            try:
                language = item["language"]
                if args.adapter == "indicconformer" and language not in {"hi", "mr"}:
                    row["status"] = "unsupported_language"
                    row["error"] = (
                        "IndicConformer adapter routes one language model (hi or mr). "
                        "For mixed-language clips, set language to the dominant-language "
                        "route and retain the mixed-language reference/scenario."
                    )
                    rows.append(row)
                    continue
                cache_key = language if args.adapter == "indicconformer" else "auto"
                if cache_key not in recognizers:
                    started = time.perf_counter()
                    if args.adapter == "indicconformer":
                        recognizers[cache_key] = adapter_class(model_root, language, args.threads)
                    elif args.adapter == "sherpa_whisper":
                        recognizers[cache_key] = adapter_class(
                            model_root, language="auto", threads=args.threads,
                        )
                    else:
                        recognizers[cache_key] = adapter_class(
                            model_root, language="auto", threads=args.threads,
                            model_path=whisper_model,
                        )
                    adapter_init_seconds[cache_key] = time.perf_counter() - started
                samples, sample_rate = read_wav(audio_root / item["file"], args.max_seconds)
                duration = len(samples) / sample_rate
                started = time.perf_counter()
                transcript = recognizers[cache_key].transcribe(samples, sample_rate)
                elapsed = time.perf_counter() - started
                row.update({
                    "status": "ok",
                    "hypothesis": transcript,
                    "wer": wer(row["reference"], transcript),
                    "cer": cer(row["reference"], transcript),
                    "audio_seconds": duration,
                    "inference_seconds": elapsed,
                    "rtf": elapsed / duration,
                    "adapter_init_seconds": adapter_init_seconds[cache_key],
                })
            except Exception as exc:
                row["status"] = "error"
                row["error"] = f"{type(exc).__name__}: {exc}"
            row["process_rss_mb_after"] = psutil.Process().memory_info().rss / (1024 * 1024)
            row["system_available_mb_after"] = psutil.virtual_memory().available / (1024 * 1024)
            rows.append(row)
    finally:
        monitor.stop()

    results_dir = ROOT / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    successful = [r for r in rows if r["status"] == "ok"]
    latencies = [r["inference_seconds"] for r in successful]
    final_system = psutil.virtual_memory()
    audio_bytes = folder_bytes(audio_root)
    db_metrics_after = database_footprint(args.db_path.resolve() if args.db_path else None)
    db_metrics = {
        "before": db_metrics_before,
        "after": db_metrics_after,
        "delta_bytes": (
            db_metrics_after["total_bytes"] - db_metrics_before["total_bytes"]
            if args.db_path else None
        ),
    }
    report = {
        "schema_version": 2,
        "adapter": args.adapter,
        "threads": args.threads,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "manifest": str(manifest_path),
        "hardware": {
            "platform": __import__("platform").platform(),
            "processor": __import__("platform").processor(),
            "logical_cpu_count": psutil.cpu_count(logical=True),
            "physical_cpu_count": psutil.cpu_count(logical=False),
            "total_ram_mb": round(baseline_system.total / (1024 * 1024), 1),
        },
        "memory": {
            "baseline_python_process_rss_mb": baseline_process_rss / (1024 * 1024),
            "peak_benchmark_and_child_rss_mb": monitor.peak_tree_rss / (1024 * 1024),
            "peak_watched_rxpharma_process_tree_rss_mb": monitor.peak_watched_rss / (1024 * 1024),
            "peak_combined_benchmark_and_watched_app_rss_mb": monitor.peak_combined_rss / (1024 * 1024),
            "peak_process_tree_uss_mb": monitor.peak_tree_uss / (1024 * 1024),
            "watched_pids": args.watch_pid,
            "baseline_system_available_mb": baseline_system.available / (1024 * 1024),
            "minimum_sampled_system_available_mb": (
                min(monitor.system_available_samples) / (1024 * 1024)
                if monitor.system_available_samples else None
            ),
            "baseline_system_memory_percent": baseline_system.percent,
            "peak_sampled_system_memory_percent": (
                max(monitor.system_percent_samples) if monitor.system_percent_samples else None
            ),
            "peak_sampled_swap_used_mb": (
                max(monitor.swap_used_samples) / (1024 * 1024)
                if monitor.swap_used_samples else None
            ),
            "final_system_available_mb": final_system.available / (1024 * 1024),
        },
        "cpu": {
            "mean_sampled_process_tree_cpu_percent": (
                statistics.mean(monitor.cpu_samples) if monitor.cpu_samples else None
            ),
            "peak_sampled_process_tree_cpu_percent": (
                max(monitor.cpu_samples) if monitor.cpu_samples else None
            ),
        },
        "storage": {
            "model_and_runtime_bytes": model_file_bytes,
            "model_and_runtime_mb": round(model_file_bytes / (1024 * 1024), 2),
            "audio_corpus_bytes": audio_bytes,
            "audio_corpus_mb": round(audio_bytes / (1024 * 1024), 2),
            "results_directory_bytes_before_this_report": folder_bytes(results_dir),
            "database": db_metrics,
        },
        "adapter_initialization_seconds_by_route": adapter_init_seconds,
        "measured_utterance_latency_p50_seconds": percentile(latencies, 50),
        "measured_utterance_latency_p95_seconds": percentile(latencies, 95),
        "successful_utterances": len(successful),
        "unsupported_utterances": sum(r["status"] == "unsupported_language" for r in rows),
        "failed_utterances": sum(r["status"] == "error" for r in rows),
        "results": rows,
        "limitations": [
            "Process-tree sampling includes whisper.cpp child processes but may miss very short-lived peaks.",
            "System RAM metrics include Windows and unrelated background applications; close unrelated workloads for repeatability.",
            "SQLite DB/WAL/SHM are measured by read-only file stat only when --db-path is supplied; no database is opened or modified.",
            "WER/CER are text similarity indicators; manually inspect code-switch segments and pharmacy-critical fields.",
            "IndicConformer mixed-language tests use the manifest's dominant-language route; it is not a true multilingual decoder.",
            "Run on target hardware with RxPharma open to measure the combined application working set.",
        ],
    }
    json_path = results_dir / f"results-{stamp}.json"
    csv_path = results_dir / f"results-{stamp}.csv"
    for row in rows:
        row.update({
            "peak_benchmark_and_child_rss_mb": report["memory"]["peak_benchmark_and_child_rss_mb"],
            "peak_watched_rxpharma_process_tree_rss_mb": report["memory"]["peak_watched_rxpharma_process_tree_rss_mb"],
            "peak_combined_benchmark_and_watched_app_rss_mb": report["memory"]["peak_combined_benchmark_and_watched_app_rss_mb"],
            "minimum_sampled_system_available_mb": report["memory"]["minimum_sampled_system_available_mb"],
            "peak_sampled_system_memory_percent": report["memory"]["peak_sampled_system_memory_percent"],
            "mean_sampled_process_tree_cpu_percent": report["cpu"]["mean_sampled_process_tree_cpu_percent"],
            "model_and_runtime_mb": report["storage"]["model_and_runtime_mb"],
            "audio_corpus_mb": report["storage"]["audio_corpus_mb"],
            "database_before_bytes": db_metrics_before["total_bytes"],
            "database_after_bytes": db_metrics_after["total_bytes"],
            "database_delta_bytes": db_metrics["delta_bytes"],
        })
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if rows:
        with csv_path.open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    print(f"Adapter: {args.adapter}; threads: {args.threads}")
    print(f"OK: {len(successful)} | unsupported: {report['unsupported_utterances']} | errors: {report['failed_utterances']}")
    print(f"Peak benchmark + whisper child RSS: {report['memory']['peak_benchmark_and_child_rss_mb']:.1f} MB")
    print(f"Peak watched RxPharma process-tree RSS: {report['memory']['peak_watched_rxpharma_process_tree_rss_mb']:.1f} MB")
    print(f"Peak combined RSS: {report['memory']['peak_combined_benchmark_and_watched_app_rss_mb']:.1f} MB")
    print(f"Minimum system available RAM: {report['memory']['minimum_sampled_system_available_mb']}")
    print(f"Model/runtime footprint: {report['storage']['model_and_runtime_mb']:.1f} MB")
    print(f"DB footprint after run: {db_metrics_after['total_bytes']} bytes (None means not supplied)")
    print(f"Measured utterance latency p50/p95: {report['measured_utterance_latency_p50_seconds']} / {report['measured_utterance_latency_p95_seconds']} seconds")
    print(f"JSON: {json_path}")
    print(f"CSV:  {csv_path}")
    return 0 if successful else 2


if __name__ == "__main__":
    raise SystemExit(main())
