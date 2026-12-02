"""Download and lock only the selected benchmark model files."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download

ROOT = Path(__file__).resolve().parent
MODEL_ROOT = ROOT / ".models"
REPO = "parismitaglobalsolutions/indicconformer-sherpa-onnx"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", choices=["indicconformer"], required=True)
    parser.add_argument("--include-hinglish", action="store_true")
    args = parser.parse_args()

    api = HfApi()
    info = api.model_info(REPO, revision="main")
    revision = info.sha
    patterns = ["tokens.txt", "hi/model.int8.onnx", "mr/model.int8.onnx"]
    if args.include_hinglish:
        patterns += [
            "hi-hinglish-swift/encoder.int8.onnx",
            "hi-hinglish-swift/decoder.int8.onnx",
            "hi-hinglish-swift/tokens.txt",
        ]

    local = Path(snapshot_download(
        repo_id=REPO,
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
        "repository": REPO,
        "revision": revision,
        "resolved_at_utc": info.last_modified.isoformat() if info.last_modified else None,
        "files": files,
        "license_review": "Pending: verify upstream and community-export redistribution notices before commercial bundling.",
    }
    MODEL_ROOT.mkdir(parents=True, exist_ok=True)
    (MODEL_ROOT / "model-lock.json").write_text(
        json.dumps(lock, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Downloaded {len(files)} files from {REPO}@{revision}")
    print(f"Model directory: {local}")
    print(f"Local lock: {MODEL_ROOT / 'model-lock.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
