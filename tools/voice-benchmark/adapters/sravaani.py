"""Explicit placeholder for the SraVaani community ONNX conversion.

This adapter intentionally refuses to run until the custom TDT frontend/decoder
has been ported and validated. It must not silently substitute the PyTorch
Transformers implementation or claim that SraVaani was benchmarked.
"""
from __future__ import annotations

from pathlib import Path


class SraVaaniNotReady(RuntimeError):
    pass


class SraVaani:
    name = "sravaani"

    def __init__(self, model_root: Path, language: str, threads: int = 2):
        raise SraVaaniNotReady(
            "SraVaani is not executable in this benchmark yet. Its community "
            "ONNX export uses a custom TDT decoder; the published sample frontend "
            "uses Torch, and the FP32 encoder is about 1.77 GB. A lightweight "
            "Windows CPU frontend/decoder adapter and 4 GB memory assessment "
            "are required before enabling it."
        )
