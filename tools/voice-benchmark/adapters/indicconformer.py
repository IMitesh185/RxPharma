"""Sherpa-ONNX adapter for the community AI4Bharat IndicConformer CTC exports."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import sherpa_onnx


class IndicConformer:
    name = "indicconformer"

    def __init__(self, model_root: Path, language: str, threads: int = 2):
        if language not in {"hi", "mr"}:
            raise ValueError(
                f"IndicConformer adapter supports hi/mr only; got {language!r}. "
                "Use a separate model family for English or code-switching."
            )
        model = model_root / language / "model.int8.onnx"
        tokens = model_root / "tokens.txt"
        missing = [str(p) for p in (model, tokens) if not p.is_file()]
        if missing:
            raise FileNotFoundError("Missing model assets: " + ", ".join(missing))
        self.language = language
        self.model_path = model
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=str(model),
            tokens=str(tokens),
            num_threads=threads,
            decoding_method="greedy_search",
        )

    def transcribe(self, samples: np.ndarray, sample_rate: int) -> str:
        stream = self.recognizer.create_stream()
        stream.accept_waveform(sample_rate, samples.astype(np.float32, copy=False))
        self.recognizer.decode_stream(stream)
        return str(stream.result.text).strip()
