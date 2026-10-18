"""Adapters for the OCR port (Module 11). Real OCR across distributor invoice
formats is the plan's highest risk, so it enters as a **proposal behind a verify
gate** — never silent truth. `DemoOcrEngine` returns a canned parsed invoice with
a deliberately low-confidence field (expiry) that the pharmacist must complete
before the line can be verified/accepted (ADR-017)."""
from __future__ import annotations


class DemoOcrEngine:
    """Dev OCR: a stand-in that 'parses' an arriving invoice into a draft proposal.
    A real engine lands behind this same port; the verify gate makes per-field
    accuracy non-critical to correctness."""

    def parse(self, artifact: bytes | None = None) -> dict:
        return {
            "distributor": "MediSupply Distributors",
            "invoiceNo": "MS-2506-0043",
            "date": "2025-06-14",
            "source": "ocr",
            "lines": [
                {
                    "medId": "prod-crocin", "medName": "Crocin 650", "orderedQty": 50,
                    "batchNo": "CR650-2506",
                    "exp": "",           # low confidence -> forces human entry at verify
                    "mrp": 3200, "rate": 2200, "confidence": 0.42,
                }
            ],
        }
