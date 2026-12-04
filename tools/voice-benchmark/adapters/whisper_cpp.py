"""In-process Whisper.cpp adapter using pywhispercpp with explicit auto detection."""
from __future__ import annotations
import tempfile
from pathlib import Path
from typing import Any
import numpy as np
import soundfile as sf
from pywhispercpp.model import Model

class WhisperCpp:
    name = "whisper_cpp"
    def __init__(self, model_root: Path, language: str | None = None, threads: int = 2,
                 *, model_path: Path | None = None, **kwargs: Any):
        self.model_path = Path(model_path or model_root / "ggml-small-q5_1.bin").resolve()
        if not self.model_path.is_file():
            raise FileNotFoundError(f"Whisper model not found: {self.model_path}")
        self.threads = threads
        requested_language = (language or "").strip()
        self.language = "" if requested_language.lower() in {"", "auto"} else requested_language
        self.detect_language = not bool(self.language)
        self.model = Model(
            str(self.model_path), n_threads=threads, language=self.language,
            detect_language=self.detect_language, translate=False,
            print_progress=False, print_realtime=False, print_timestamps=False,
        )
    def transcribe(self, samples: np.ndarray, sample_rate: int) -> str:
        if sample_rate != 16000:
            raise ValueError(f"Whisper adapter expects 16000 Hz; got {sample_rate}")
        audio = np.asarray(samples, dtype=np.float32).reshape(-1)
        with tempfile.TemporaryDirectory(prefix="rxpharma-whisper-") as temp:
            audio_path = Path(temp) / "input.wav"
            sf.write(audio_path, audio, sample_rate, subtype="PCM_16")
            segments = self.model.transcribe(
                str(audio_path), language=self.language,
                detect_language=self.detect_language, translate=False,
            )
        texts = []
        for segment in segments or []:
            value = getattr(segment, "text", segment)
            if value:
                texts.append(str(value))
        return " ".join(texts).strip()
