"""Offline Whisper adapter using sherpa-onnx split ONNX models."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import sherpa_onnx


def _find_first(directory: Path, patterns: list[str], label: str) -> Path:
    for pattern in patterns:
        matches = sorted(directory.glob(pattern))
        if matches:
            return matches[0].resolve()
    raise FileNotFoundError(
        f"Could not find {label} in {directory}. Checked patterns: {patterns}"
    )


class SherpaWhisper:
    name = "sherpa_whisper"

    def __init__(
        self,
        model_root: Path,
        language: str = "auto",
        threads: int = 2,
        *,
        encoder_path: Path | None = None,
        decoder_path: Path | None = None,
        tokens_path: Path | None = None,
        task: str = "transcribe",
        **kwargs: Any,
    ):
        self.model_dir = Path(model_root).resolve()
        if not self.model_dir.is_dir():
            raise FileNotFoundError(f"Sherpa Whisper model directory not found: {self.model_dir}")

        self.encoder_path = (
            Path(encoder_path).resolve()
            if encoder_path
            else _find_first(
                self.model_dir,
                ["*encoder*.int8.onnx", "*encoder*.onnx"],
                "Whisper encoder ONNX file",
            )
        )
        self.decoder_path = (
            Path(decoder_path).resolve()
            if decoder_path
            else _find_first(
                self.model_dir,
                ["*decoder*.int8.onnx", "*decoder*.onnx"],
                "Whisper decoder ONNX file",
            )
        )
        self.tokens_path = (
            Path(tokens_path).resolve()
            if tokens_path
            else _find_first(
                self.model_dir,
                ["*tokens*.txt", "tokens.txt"],
                "Whisper tokens file",
            )
        )

        for file_path in (self.encoder_path, self.decoder_path, self.tokens_path):
            if not file_path.is_file():
                raise FileNotFoundError(f"Required Sherpa Whisper file not found: {file_path}")

        self.threads = threads
        # Pass empty string for auto language detection in sherpa-onnx Whisper
        self.language = "" if not language or language == "auto" else language
        self.task = task

        self.recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(self.encoder_path),
            decoder=str(self.decoder_path),
            tokens=str(self.tokens_path),
            num_threads=threads,
            language=self.language,
            task=self.task,
        )

    def transcribe(self, samples: np.ndarray, sample_rate: int) -> str:
        if sample_rate != 16000:
            raise ValueError(f"SherpaWhisper adapter expects 16000 Hz; got {sample_rate}")
        audio = np.asarray(samples, dtype=np.float32).reshape(-1)
        stream = self.recognizer.create_stream()
        stream.accept_waveform(sample_rate, audio)
        self.recognizer.decode_stream(stream)
        text = getattr(stream.result, "text", "") if stream.result is not None else ""
        return str(text).strip()