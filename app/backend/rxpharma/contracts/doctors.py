"""Doctor master (prescriber directory). A first-class record so a scheduled sale
can name a real prescriber, a patient can be linked to the doctor they visit, and
later features (regimens, referrals, follow-ups) can build on top of it.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class DoctorUpsertInput(BaseModel):
    doctorId: Optional[str] = None
    name: str
    phone: Optional[str] = None
    address: Optional[str] = None
    speciality: str = ""
    regNo: str = ""            # medical registration number


class DoctorView(BaseModel):
    doctorId: str
    name: str
    phone: Optional[str] = None
    address: Optional[str] = None
    speciality: str = ""
    regNo: str = ""
