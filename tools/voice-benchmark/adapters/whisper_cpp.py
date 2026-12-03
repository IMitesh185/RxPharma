"""whisper.cpp CLI adapter. The CLI is measured as a child process by benchmark.py."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf


class WhisperCpp:
    name = "whisper_cpp"

    def __init__(
        self,
        model_root: Path,
        language: str,
        threads: int = 2,
        *,
        cli_path: Path,
        model_path: Path,
    ):
        self.cli_path = cli_path.resolve()
        self.model_path = model_path.resolve()
        if not self.cli_path.is_file():
            raise FileNotFoundError(f"whisper-cli not found: {self.cli_path}")
        if not self.model_path.is_file():
            raise FileNotFoundError(f"Whisper model not found: {self.model_path}")
        self.threads = threads

    def transcribe(self, samples: np.ndarray, sample_rate: int) -> str:
        if sample_rate != 16000:
            raise ValueError(f"Whisper adapter expects 16000 Hz; got {sample_rate}")
        with tempfile.TemporaryDirectory(prefix="rxpharma-whisper-") as temp:
            temp_path = Path(temp)
            audio_path = temp_path / "input.wav"
            output_prefix = temp_path / "transcript"
            sf.write(audio_path, samples, sample_rate, subtype="PCM_16")
            command = [
                str(self.cli_path),
                "--model", str(self.model_path),
                "--file", str(audio_path),
                "--language", "auto",
                "--threads", str(self.threads),
                "--no-timestamps",
                "--output-txt",
                "--output-file", str(output_prefix),
                "--no-prints",
            ]
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                check=False,
            )
            transcript_path = output_prefix.with_suffix(".txt")
            if completed.returncode != 0:
                detail = (completed.stderr or completed.stdout).strip()
                raise RuntimeError(
                    f"whisper-cli exited {completed.returncode}: {detail[-2000:]}"
                )
            if not transcript_path.is_file():
                raise RuntimeError(
                    "whisper-cli completed without creating transcript.txt. "
                    f"stdout={completed.stdout[-1000:]!r}; stderr={completed.stderr[-1000:]!r}"
                )
            return transcript_path.read_text(encoding="utf-8", errors="replace").strip()
