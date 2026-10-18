"""Adapters for the ``DocumentPrinter`` port. ``FilePrinter`` writes the bill to a
local sink — a stand-in for a real thermal-printer adapter until that lands — and
honours the port contract: returns ``True`` when the artifact is produced. The
composition root (api) chooses which adapter to wire (ADR-015); nothing else
imports a concrete printer.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone


class FilePrinter:
    """Writes each bill as a small text artifact under ``out_dir``."""

    def __init__(self, out_dir: str) -> None:
        self._dir = out_dir
        os.makedirs(out_dir, exist_ok=True)

    def enqueue(self, doc_ref: str, profile: str) -> bool:
        safe = doc_ref.replace(":", "_").replace("/", "_").replace("\\", "_")
        path = os.path.join(self._dir, f"{safe}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(
                "RxPharma bill\n"
                f"ref: {doc_ref}\n"
                f"profile: {profile}\n"
                f"printed_at: {datetime.now(timezone.utc).isoformat()}\n"
            )
        return True
