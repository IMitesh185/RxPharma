"""Mailbox (Receiving import, Stage 1) contracts — connecting a distributor
mailbox and the queue of bill files fetched from it.

The app password is a secret. It enters through ``ConfigureMailboxInput`` and is
sealed at rest by the handler (DPAPI). It is NEVER placed in a domain event, a
read model, a view, or a log — only the sealed blob is persisted operationally.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class ConfigureMailboxInput(BaseModel):
    address: str                              # the mailbox address to read (e.g. a Gmail address)
    appPassword: str                          # 16-char app password — sealed at rest, never logged
    host: str = "imap.gmail.com"
    port: int = Field(default=993, ge=1)


class RecordFetchedInput(BaseModel):
    uid: str                                  # stable per-mailbox message id (the dedupe key)
    sender: str = ""
    subject: str = ""
    distributor: str = ""                     # best-effort guess; "" when unknown
    filename: str
    fmt: str                                  # pdf | xls | csv
    size: int = 0
    receivedAt: str = ""
    storagePath: str = ""


class MarkBroughtInInput(BaseModel):
    fetchId: str
    outcome: str = "brought_in"               # brought_in | dismissed


class ParsedLineView(BaseModel):
    """One medicine as printed on the bill. This is the candidate set receiving
    verifies the physical strips against, so batch and expiry matter most."""

    medName: str = ""
    batchNo: str = ""
    exp: str = ""                             # MM/YY as printed
    pack: str = ""                            # as printed ("10 TABS")
    qty: int = 0                              # 0 when it could not be established
    mrp: int = 0                              # paise
    rate: int = 0                             # paise
    amount: int = 0                           # paise
    # From the distributor's file when it carries them (0 / blank = not stated).
    free: int = 0
    taxable: int = 0                          # paise, after every discount, before GST
    gstBps: int = 0
    hsn: str = ""
    productCode: str = ""                     # the distributor's own item code
    mfr: str = ""


class RecordParsedInput(BaseModel):
    fetchId: str
    status: str                               # parsed | needs_ocr | unreadable
    distributor: str = ""                     # read from the bill (the hard copy names its issuer)
    invoiceNo: str = ""
    date: str = ""
    totalItems: int = 0                       # sum of line quantities
    billValue: int = 0                        # paise
    lineCount: int = 0
    lines: list[ParsedLineView] = []
    vendorGstin: str = ""
    buyerGstin: str = ""
    warnings: list[str] = []


class BillLinesView(BaseModel):
    fetchId: str
    invoiceNo: str = ""
    distributor: str = ""
    date: str = ""                            # as printed on the bill
    parseStatus: str = "pending"
    totalItems: int = 0
    billValue: int = 0
    broughtIn: bool = False                   # already taken into receiving
    lines: list[ParsedLineView] = []
    vendorGstin: str = ""
    buyerGstin: str = ""
    warnings: list[str] = []                  # for the pharmacist to look at; never blocks


class MailStatusView(BaseModel):
    configured: bool = False
    address: str = ""
    host: str = ""
    lastFetchAt: str = ""
    lastError: str = ""
    encrypted: bool = True                    # False only in a non-Windows dev fallback
    waiting: int = 0                          # fetched bills not yet brought in


class MailInboundView(BaseModel):
    fetchId: str
    distributor: str = ""
    sender: str = ""
    subject: str = ""
    filename: str = ""
    fmt: str = ""
    size: int = 0
    receivedAt: str = ""
    status: str = "fetched"                   # fetched | brought_in | dismissed
    parseStatus: str = "pending"              # pending | parsed | needs_ocr | unreadable
    invoiceNo: str = ""
    totalItems: int = 0                       # sum of line quantities (0 until parsed)
    billValue: int = 0                        # paise (0 until parsed)
    lineCount: int = 0
