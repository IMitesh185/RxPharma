"""Strict preflight validation for the local STT benchmark corpus."""
from __future__ import annotations
import argparse
import json
import wave
from pathlib import Path
from typing import Any

def validate(manifest_path: Path, max_seconds: float = 10.0) -> list[str]:
    manifest_path = manifest_path.resolve()
    try:
        manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"Cannot read manifest {manifest_path}: {type(exc).__name__}: {exc}"]
    errors: list[str] = []
    if manifest.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    utterances = manifest.get("utterances")
    if not isinstance(utterances, list) or not utterances:
        return errors + ["utterances must be a non-empty list"]
    audio_root = (manifest_path.parent / manifest.get("audio_root", "audio")).resolve()
    seen_ids: set[str] = set()
    seen_files: set[str] = set()
    for index, item in enumerate(utterances):
        prefix = f"utterances[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix} must be an object")
            continue
        sample_id = str(item.get("id", "")).strip()
        filename = str(item.get("file", "")).strip()
        language = str(item.get("language", "")).strip()
        scenario = str(item.get("scenario", "")).strip()
        reference = str(item.get("reference", "")).strip()
        expected = item.get("expected")
        if not sample_id:
            errors.append(f"{prefix}: missing id")
        elif sample_id in seen_ids:
            errors.append(f"{prefix}: duplicate id {sample_id!r}")
        seen_ids.add(sample_id)
        if not filename:
            errors.append(f"{prefix} ({sample_id}): missing file")
        elif filename in seen_files:
            errors.append(f"{prefix} ({sample_id}): duplicate file {filename!r}")
        seen_files.add(filename)
        if language not in {"hi", "mr"}:
            errors.append(f"{prefix} ({sample_id}): language must be hi or mr, got {language!r}")
        if not scenario or scenario == "lookup":
            errors.append(f"{prefix} ({sample_id}): scenario must be descriptive, not blank/'lookup'")
        if not reference:
            errors.append(f"{prefix} ({sample_id}): reference transcript is empty")
        if not isinstance(expected, dict) or not expected:
            errors.append(f"{prefix} ({sample_id}): expected must be a non-empty object")
        if not filename:
            continue
        audio_path = (audio_root / filename).resolve()
        if audio_root not in audio_path.parents:
            errors.append(f"{prefix} ({sample_id}): file path escapes audio_root")
            continue
        if not audio_path.is_file():
            errors.append(f"{prefix} ({sample_id}): audio file not found: {audio_path}")
            continue
        try:
            with wave.open(str(audio_path), "rb") as wav:
                channels, width, rate, frames = wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()
            duration = frames / rate if rate else 0
            if channels != 1 or width != 2 or rate != 16000:
                errors.append(f"{prefix} ({sample_id}): expected mono PCM16/16kHz; got channels={channels}, sample_width={width}, sample_rate={rate}")
            if frames <= 0 or duration > max_seconds:
                errors.append(f"{prefix} ({sample_id}): duration {duration:.2f}s outside (0, {max_seconds:.2f}]")
        except (wave.Error, OSError) as exc:
            errors.append(f"{prefix} ({sample_id}): invalid WAV: {exc}")
    return errors

def main() -> int:
    parser = argparse.ArgumentParser(description="Validate RxPharma voice benchmark manifest and audio.")
    parser.add_argument("--manifest", type=Path, default=Path("corpus/manifest.json"))
    parser.add_argument("--max-seconds", type=float, default=10.0)
    args = parser.parse_args()
    errors = validate(args.manifest, args.max_seconds)
    if errors:
        print(f"Preflight FAILED: {len(errors)} issue(s)")
        for error in errors:
            print(f" - {error}")
        return 2
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    print(f"Preflight OK: {len(manifest['utterances'])} utterances; references and WAV metadata validated.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
