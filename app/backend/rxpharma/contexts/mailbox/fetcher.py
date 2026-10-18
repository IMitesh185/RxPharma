"""IMAP mail fetcher — the real adapter behind the ``MailFetcher`` port.

**Read-only**: the mailbox is opened with ``readonly=True`` so nothing is marked
seen, deleted, or moved. It pulls only PDF/Excel/CSV attachments from recent
messages and returns the raw bytes; deciding which are new (and parsing them) is
not this adapter's job. A down network or a bad login raises — the caller records
the error and falls back to the manual drop-zone (DP-14).
"""
from __future__ import annotations

import email
import imaplib
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

from ...kernel.ports import FetchedBill, MailCreds

_BILL_EXT = {"pdf": "pdf", "xls": "xls", "xlsx": "xls", "csv": "csv"}


def _fmt_of(filename: str) -> str | None:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return _BILL_EXT.get(ext)


def _text(raw: str | None) -> str:
    if not raw:
        return ""
    try:
        return str(make_header(decode_header(raw)))
    except Exception:
        return raw


def _bills_from_message(msg, num) -> list[FetchedBill]:  # noqa: ANN001
    base_id = msg.get("Message-ID") or f"seq-{num.decode(errors='ignore')}"
    sender = _text(msg.get("From"))
    subject = _text(msg.get("Subject"))
    received = ""
    try:
        dt = parsedate_to_datetime(msg.get("Date"))
        received = dt.isoformat() if dt else ""
    except Exception:
        received = ""
    out: list[FetchedBill] = []
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        filename = _text(part.get_filename())
        if not filename:
            continue
        fmt = _fmt_of(filename)
        if not fmt:
            continue
        content = part.get_payload(decode=True) or b""
        out.append(FetchedBill(
            uid=f"{base_id}::{filename}", sender=sender, subject=subject,
            received_at=received, filename=filename, fmt=fmt, content=content,
        ))
    return out


class ImapMailFetcher:
    def fetch_bills(self, creds: MailCreds, allow: list[str], limit: int = 50) -> list[FetchedBill]:
        if not allow:
            return []  # fail-closed: no approved distributor senders -> fetch nothing
        conn = imaplib.IMAP4_SSL(creds.host, creds.port)
        try:
            conn.login(creds.address, creds.secret)
            conn.select("INBOX", readonly=True)
            # Server-side filter: only messages FROM an approved distributor sender
            # are ever fetched, so a bank statement (different sender) never downloads.
            ordered: list[bytes] = []
            seen: set[bytes] = set()
            for sender in allow:
                typ, data = conn.search(None, "FROM", f'"{sender}"')
                if typ != "OK" or not data or not data[0]:
                    continue
                for mid in data[0].split():
                    if mid not in seen:
                        seen.add(mid)
                        ordered.append(mid)
            out: list[FetchedBill] = []
            for num in reversed(ordered[-limit:]):        # most recent `limit`
                typ, msg_data = conn.fetch(num, "(RFC822)")
                if typ != "OK" or not msg_data or not msg_data[0]:
                    continue
                msg = email.message_from_bytes(msg_data[0][1])
                out.extend(_bills_from_message(msg, num))
            return out
        finally:
            try:
                conn.logout()
            except Exception:
                pass
