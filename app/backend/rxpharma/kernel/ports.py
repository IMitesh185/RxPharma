"""HAL port protocols + stub adapters (ADR-015, Build Plan M0).

Every device/edge capability enters the core through a port. Stubs exist from
M0 so no workflow ever has a hard hardware dependency; each real adapter lands
in its milestone. A missing/degraded device returns a "not available" signal
(None / False) — the caller falls back to a manual path, never blocks (DP-14).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Protocol, runtime_checkable


@runtime_checkable
class BarcodeReader(Protocol):
    def decode(self, image: bytes) -> Optional[str]: ...


@runtime_checkable
class OcrEngine(Protocol):
    def parse(self, artifact: bytes) -> Optional[dict]: ...


@runtime_checkable
class DocumentPrinter(Protocol):
    def enqueue(self, doc_ref: str, profile: str) -> bool: ...


@runtime_checkable
class ColdChainSensor(Protocol):
    def read_celsius(self) -> Optional[float]: ...


@runtime_checkable
class DispenseActuator(Protocol):
    def pick(self, batch_id: str) -> bool: ...


@runtime_checkable
class MessagingCourier(Protocol):
    def send(self, to: Optional[str], message: str) -> bool: ...


@dataclass
class MailCreds:
    host: str
    port: int
    address: str
    secret: str


@dataclass
class FetchedBill:
    uid: str            # stable per-mailbox id (dedupe key)
    sender: str
    subject: str
    received_at: str
    filename: str
    fmt: str            # pdf | xls | csv
    content: bytes


@runtime_checkable
class MailFetcher(Protocol):
    """Read distributor bill attachments from a mailbox. Read-only; fetches ONLY
    from the approved senders in ``allow`` (empty allow => fetch nothing)."""
    def fetch_bills(self, creds: MailCreds, allow: list[str], limit: int = 50) -> list[FetchedBill]: ...


@dataclass
class ParsedBillLine:
    name: str = ""
    qty: int = 0            # units on the line
    rate: int = 0          # paise per unit
    mrp: int = 0           # paise
    amount: int = 0        # paise (line total)
    batch: str = ""
    exp: str = ""
    pack: str = ""         # as printed ("10 TABS"), a column of its own on the bill
    # Carried when the distributor's file has them (0 / blank = not stated).
    free: int = 0          # free (scheme) units on top of qty
    taxable: int = 0       # paise, line value after every discount, before GST
    gst_bps: int = 0       # total GST rate in basis points (500 = 5%)
    hsn: str = ""
    product_code: str = "" # the distributor's own item code
    mfr: str = ""


@dataclass
class ParsedBill:
    """Structured read of a downloaded bill. Money is paise; ``total_items`` is a
    unit count (sum of line quantities). ``status`` is honest: a file we cannot
    read yields ``needs_ocr`` (scanned image) or ``unreadable`` — never numbers we
    invented. ``warnings`` are things the pharmacist should look at; they never
    block the import."""
    status: str = "pending"          # pending | parsed | needs_ocr | unreadable
    invoice_no: str = ""
    date: str = ""
    distributor: str = ""
    total_items: int = 0
    bill_value: int = 0              # paise
    lines: list[ParsedBillLine] = field(default_factory=list)
    confidence: float = 0.0
    vendor_gstin: str = ""
    buyer_gstin: str = ""
    warnings: list[str] = field(default_factory=list)


@runtime_checkable
class BillParser(Protocol):
    """Read a downloaded bill file into structured values (invoice no, line
    quantities, totals). Best-effort and honest: a scanned image PDF with no text
    returns ``needs_ocr`` (OCR is a later adapter that slots in here)."""
    def parse(self, path: str, fmt: str) -> ParsedBill: ...



# --- M0 stub adapters: present, honest, non-blocking -------------------------

class StubBarcodeReader:
    def decode(self, image: bytes) -> Optional[str]:
        return None  # not available -> manual entry


class StubOcrEngine:
    def parse(self, artifact: bytes) -> Optional[dict]:
        return None  # not available -> manual entry


class StubDocumentPrinter:
    def enqueue(self, doc_ref: str, profile: str) -> bool:
        return False  # device down -> queue + hand-write fallback


class StubColdChainSensor:
    def read_celsius(self) -> Optional[float]:
        return None  # silent sensor -> "no record", never fabricated


class NoopDispenseActuator:
    def pick(self, batch_id: str) -> bool:
        return True  # v1 no-op (ADR-021)


class StubMessagingCourier:
    def send(self, to: Optional[str], message: str) -> bool:
        return False  # offline -> outbox holds; no-phone -> skip


class StubMailFetcher:
    def fetch_bills(self, creds: MailCreds, allow: list[str], limit: int = 50) -> list[FetchedBill]:
        return []  # no mailbox / offline -> nothing (manual drop-zone fallback)


class StubBillParser:
    def parse(self, path: str, fmt: str) -> ParsedBill:
        return ParsedBill(status="unreadable")  # no reader -> honest "couldn't read"
