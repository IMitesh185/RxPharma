"""Credential sealing for the mailbox app-password (ADR-015: a device credential
enters through the composition root, never the event log).

On Windows the secret is sealed with **DPAPI** (``CryptProtectData``) — tied to
the logged-in Windows user, no key to manage, and decryptable only by this
account on this machine. Off Windows (dev/CI) there is no DPAPI, so we fall back
to a reversible encoding that is explicitly NOT secure and flags ``available =
False`` — the code runs, but nobody mistakes it for protection.

The plaintext password is held only for the moment a mailbox is opened; it never
touches an event, a read model, or a log.
"""
from __future__ import annotations

import base64
import ctypes

_PLAIN_MARKER = b"plain:"


class _DataBlob(ctypes.Structure):
    # DATA_BLOB { DWORD cbData; BYTE* pbData; }
    _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_char))]


class DpapiCrypto:
    def __init__(self, description: str = "rxpharma-mailbox") -> None:
        self._desc = description
        self.available = hasattr(ctypes, "windll")

    def protect(self, plaintext: str) -> bytes:
        if not self.available:  # dev/CI fallback — NOT encryption
            return _PLAIN_MARKER + base64.b64encode(plaintext.encode("utf-8"))
        blob_in = self._blob(plaintext.encode("utf-8"))
        blob_out = _DataBlob()
        ok = ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(blob_in), self._desc, None, None, None, 0, ctypes.byref(blob_out)
        )
        if not ok:
            raise OSError("CryptProtectData failed")
        try:
            return ctypes.string_at(blob_out.pbData, int(blob_out.cbData))
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)

    def unprotect(self, sealed: bytes) -> str:
        if sealed.startswith(_PLAIN_MARKER):
            return base64.b64decode(sealed[len(_PLAIN_MARKER):]).decode("utf-8")
        blob_in = self._blob(sealed)
        blob_out = _DataBlob()
        ok = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
        )
        if not ok:
            raise OSError("CryptUnprotectData failed")
        try:
            return ctypes.string_at(blob_out.pbData, int(blob_out.cbData)).decode("utf-8")
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)

    @staticmethod
    def _blob(data: bytes) -> "_DataBlob":
        buf = ctypes.create_string_buffer(data, len(data))
        return _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
