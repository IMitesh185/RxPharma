"""Frozen value semantics shared across M1 contexts."""
from __future__ import annotations

from typing import Literal

# Money is INTEGER paise — never a float (Database/Standards serialization rule).
Money = int

Method = Literal["paid", "udhar", "cash", "upi"]


def requires_prescription(schedule: str) -> bool:
    """INV-1: H and H1 schedule classes require a valid, current prescription."""
    return schedule.strip().lower() in {"h", "h1"}


def requires_register(schedule: str) -> bool:
    """INV-2: every dispense of a scheduled (H1) product needs a contemporaneous
    Scheduled Sale Register Entry (patient, drug, qty, prescriber, date)."""
    return schedule.strip().lower() == "h1"
