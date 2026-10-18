"""Canonical error model & code registry (API Contract §7).

Two failure kinds (Backend Impl §3 BP-5):
  * DomainRejection — a business *rule* fired; not a crash. Carries the frozen
    rule code. Returned to the client as a rejection response.
  * InfraError — an infrastructure fault; degrades gracefully / retriable.

TODO(frozen: API Contract §7): the full Error Code Registry is authored in the
API Contract. Codes are added here as each module's commands are implemented
(one code per named rule). M0 needs only the infrastructure/plumbing codes.
"""
from __future__ import annotations

from enum import Enum


class ErrorCode(str, Enum):
    # --- plumbing / cross-cutting (used from M0) ---
    VALIDATION_FAILED = "VALIDATION_FAILED"
    NOT_FOUND = "NOT_FOUND"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    AGGREGATE_CONFLICT = "AGGREGATE_CONFLICT"
    INTEGRITY_FAILURE = "INTEGRITY_FAILURE"
    UNKNOWN_COMMAND = "UNKNOWN_COMMAND"
    UNKNOWN_QUERY = "UNKNOWN_QUERY"
    # --- M1 Counter domain rules (API §7) ---
    NOTHING_TO_SETTLE = "NOTHING_TO_SETTLE"
    PRICE_ABOVE_MRP = "PRICE_ABOVE_MRP"        # INV-14
    REGISTER_REQUIRED = "REGISTER_REQUIRED"    # INV-1/INV-2
    NOT_EQUIVALENT = "NOT_EQUIVALENT"          # INV-17
    ILLEGAL_TRANSITION = "ILLEGAL_TRANSITION"
    INVALID_AMOUNT = "INVALID_AMOUNT"
    NO_ACCOUNT = "NO_ACCOUNT"
    # --- M2 Receiving & Inventory domain rules (Module 01/02) ---
    DUPLICATE_INVOICE = "DUPLICATE_INVOICE"        # dedupe (distributor, invoiceNo)
    LINE_NOT_VERIFIED = "LINE_NOT_VERIFIED"        # accept gate (ADR-017)
    NOTHING_TO_ACCEPT = "NOTHING_TO_ACCEPT"        # no verified received lines
    INVALID_EXPIRY = "INVALID_EXPIRY"              # INV-4 / coherent date
    INVALID_BATCH = "INVALID_BATCH"                # batch number / product mismatch
    # --- M3 Open/Close/Cash/Cold-chain domain rules (Module 02/07) ---
    OPEN_BLOCKED = "OPEN_BLOCKED"                  # O-2 unresolved cold excursion
    NO_EXCURSION = "NO_EXCURSION"                  # disposition with nothing to dispose
    NOT_RECONCILED = "NOT_RECONCILED"              # close before reconcile
    # --- M4 Compliance & Readiness domain rules (Module 02/07) ---
    BATCH_NOT_SALEABLE = "BATCH_NOT_SALEABLE"      # INV-4/INV-20 expired/recalled/segregated
    UNKNOWN_ARTIFACT = "UNKNOWN_ARTIFACT"          # produce kind not in the allowed set
    # --- M5 Procurement & Payments domain rules (Module 05/06) ---
    CN_NOT_RECEIVED = "CN_NOT_RECEIVED"            # apply requires a received credit note
    INVALID_PAYMENT = "INVALID_PAYMENT"            # amount <= 0 or no such payable
    SCHEME_NOT_EVALUATED = "SCHEME_NOT_EVALUATED"  # accept requires an evaluation
    # --- M6 Expiry & Returns domain rules (Module 02) ---
    NOT_RETURNABLE = "NOT_RETURNABLE"              # outside the return window / not short-dated (INV-13)
    NOT_DISPOSABLE = "NOT_DISPOSABLE"              # only expired/recalled/segregated stock is disposed
    # --- several devices on one record ---
    STALE_VERSION = "STALE_VERSION"                # changed on another device since this one last looked
    SCANS_PENDING = "SCANS_PENDING"                # scans still to send or to decide on this bill


class AppError(Exception):
    """Base for all handled errors. Never leaks a stack trace to the client."""


class DomainRejection(AppError):
    """A frozen business rule fired (API §7). Not a crash — a value to handle."""

    def __init__(self, code: ErrorCode, rule: str, message: str = "") -> None:
        self.code = code
        self.rule = rule
        self.message = message or rule
        super().__init__(f"{code.value}: {self.message}")


class InfraError(AppError):
    """An infrastructure fault (I/O, device, integrity). Degrades / retriable."""

    def __init__(self, code: ErrorCode, message: str = "", *, retriable: bool = False) -> None:
        self.code = code
        self.message = message
        self.retriable = retriable
        super().__init__(f"{code.value}: {message}")
