"""Download and lock benchmark model artifacts; never used by the packaged app."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download, snapshot_download

ROOT = Path(__file__).resolve().parent
MODEL_ROOT = ROOT / ".models"
INDIC_REPO = "parismitaglobalsolutions/indicconformer-sherpa-onnx"
WHISPER_REPO = "ggerganov/whisper.cpp"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_indicconformer(include_hinglish: bool) -> None:
    api = HfApi()
    info = api.model_info(INDIC_REPO, revision="main")
    revision = info.sha
    patterns = ["tokens.txt", "hi/model.int8.onnx", "mr/model.int8.onnx"]
    if include_hinglish:
        patterns += [
            "hi-hinglish-swift/encoder.int8.onnx",
            "hi-hinglish-swift/decoder.int8.onnx",
            "hi-hinglish-swift/tokens.txt",
        ]
    local = Path(snapshot_download(
        repo_id=INDIC_REPO,
        repo_type="model",
        revision=revision,
        allow_patterns=patterns,
        local_dir=MODEL_ROOT / "indicconformer",
    ))
    files = {}
    for relative in patterns:
        path = local / relative
        if not path.is_file():
            raise FileNotFoundError(f"Expected model asset was not downloaded: {path}")
        files[relative] = {"bytes": path.stat().st_size, "sha256": sha256(path)}
    lock = {
        "candidate": "indicconformer",
        "repository": INDIC_REPO,
        "revision": revision,
        "resolved_at_utc": info.last_modified.isoformat() if info.last_modified else None,
        "files": files,
        "license_review": "Pending: verify upstream and community-export redistribution notices before commercial bundling.",
    }
    (MODEL_ROOT / "indicconformer-model-lock.json").write_text(
        json.dumps(lock, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Downloaded IndicConformer assets from {INDIC_REPO}@{revision}")


def download_whisper(model_size: str) -> None:
    filename = f"ggml-{model_size}-q5_1.bin"
    info = HfApi().model_info(WHISPER_REPO, revision="main")
    revision = info.sha
    local = Path(hf_hub_download(
        repo_id=WHISPER_REPO,
        filename=filename,
        repo_type="model",
        revision=revision,
        local_dir=MODEL_ROOT / "whisper.cpp",
    ))
    lock = {
        "candidate": "whisper.cpp",
        "repository": WHISPER_REPO,
        "revision": revision,
        "resolved_at_utc": info.last_modified.isoformat() if info.last_modified else None,
        "files": {
            filename: {"bytes": local.stat().st_size, "sha256": sha256(local)}
        },
        "license_review": "Pending: verify upstream model and repository terms before commercial redistribution.",
        "note": "Inference uses the isolated pywhispercpp Python binding; no separate whisper-cli executable or CMake build is used.",
    }
    (MODEL_ROOT / "whisper-model-lock.json").write_text(
        json.dumps(lock, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Downloaded Whisper {model_size} Q5_1 model: {local}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--candidate",
        choices=["indicconformer", "whisper", "all"],
        required=True,
    )
    parser.add_argument("--include-hinglish", action="store_true")
    parser.add_argument("--whisper-size", choices=["base", "small"], default="small")
    args = parser.parse_args()

    MODEL_ROOT.mkdir(parents=True, exist_ok=True)
    if args.candidate in {"indicconformer", "all"}:
        download_indicconformer(args.include_hinglish)
    if args.candidate in {"whisper", "all"}:
        download_whisper(args.whisper_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
