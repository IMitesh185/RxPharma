"""Small shared helpers for comparing names printed on paper."""
from __future__ import annotations

import re


def party_key(name: str) -> str:
    """A distributor compared on letters and digits only: 'KAMAL MEDICO PVT. LTD.' (a CSV) and
    'KAMAL MEDICO PVT LTD' (the PDF of the same bill) are one distributor."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def batch_key(batch_no: str) -> str:
    """Batch numbers compared on letters and digits only: 'ab-123' and 'AB123' are one batch."""
    return re.sub(r"[^A-Z0-9]", "", (batch_no or "").upper())
