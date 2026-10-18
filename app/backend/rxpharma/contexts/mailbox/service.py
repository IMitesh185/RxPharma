"""Mail-fetch service — pulls distributor bills from the configured mailbox OFF
the request path (a background sweep, like the print/expiry drains). It reads the
sealed app password, decrypts it just long enough to open the mailbox read-only,
writes each attachment under the bills-in dir, and records it via an idempotent
command (correlation = the message uid) so re-running a sweep is harmless. It is
never invoked from inside a command transaction (avoids nested SQLite writes)."""
from __future__ import annotations

import calendar
import os
import re

from sqlalchemy import select

from ...contracts.envelopes import Command, Query
from ...kernel.buses import CommandBus, QueryBus
from ...kernel.clock import Clock
from ...kernel.db import Database
from ...kernel.names import party_key
from ...kernel.ports import BillParser, MailCreds, MailFetcher, ParsedBill
from . import STATUS_DISMISSED, MailConfigRow, MailInboundRow
from .tabular import LABELS

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _digest(headers: dict[str, str]) -> str:
    import hashlib
    return hashlib.sha1("|".join(f"{k}={v}" for k, v in sorted(headers.items())).encode("utf-8")).hexdigest()[:10]

# Read the cheapest, most reliable format of a bill first. A CSV/Excel beside a
# PDF means the exact numbers are read in milliseconds and the PDF is never OCR'd.
_FMT_RANK = {"csv": 0, "xlsx": 1, "xls": 2, "pdf": 3}


def _group_key(fetch_id: str) -> str:
    """Attachments of one email share its Message-ID; the fetch id is
    ``<message-id>::<filename>`` so the prefix groups a bill's formats together."""
    return (fetch_id or "").rsplit("::", 1)[0]


def _iso_expiry(mm_yy: str) -> str:
    """A printed expiry (MM/YY) as the LAST day of that month.

    Medicine expires at the end of its stated month, and receiving needs a real
    date to compare against today. An unreadable expiry stays empty so the verify
    gate stops it rather than inventing a date."""
    m = re.match(r"\s*(\d{1,2})\s*/\s*(\d{2,4})\s*$", mm_yy or "")
    if not m:
        return ""
    month, year = int(m.group(1)), int(m.group(2))
    if not 1 <= month <= 12:
        return ""
    year += 2000 if year < 100 else 0
    last = calendar.monthrange(year, month)[1]
    return f"{year:04d}-{month:02d}-{last:02d}"


def _iso_date(printed: str) -> str:
    """A bill date as ISO. Indian bills print DD/MM/YYYY, so the day comes first."""
    text = (printed or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        return text
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})$", text)
    if not m:
        return ""
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    year += 2000 if year < 100 else 0
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return ""
    return f"{year:04d}-{month:02d}-{day:02d}"


def _short(exc: Exception) -> str:
    raw = exc.args[0] if getattr(exc, "args", None) else exc
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    msg = str(raw) or exc.__class__.__name__
    low = msg.lower()
    if "authenticationfailed" in low or "invalid credentials" in low or "application-specific password" in low:
        return ("Gmail rejected the login. Use a 16-character App Password (not your normal "
                "password), with 2-Step Verification turned on and IMAP enabled.")
    return msg[:240]


class MailFetchService:
    def __init__(self, db: Database, command_bus: CommandBus, query_bus: QueryBus, crypto, fetcher: MailFetcher,  # noqa: ANN001
                 parser: BillParser, bills_dir: str, clock: Clock | None = None) -> None:
        self._db = db
        self._cb = command_bus
        self._qb = query_bus
        self._crypto = crypto
        self._fetcher = fetcher
        self._parser = parser
        self._dir = bills_dir
        self._clock = clock or Clock(node_id="mailfetch")
        os.makedirs(bills_dir, exist_ok=True)

    def _allowed_senders(self) -> list[str]:
        """The allowlist = the email/sender on each distributor record. Empty =>
        fail-closed (fetch nothing), so only known distributors are ever read."""
        try:
            master = self._qb.dispatch(Query(name="distributor.getMaster", params={})).data or []
        except Exception:
            return []
        seen: set[str] = set()
        allow: list[str] = []
        for d in master:
            e = str((d or {}).get("email", "")).strip()
            if e and e.lower() not in seen:
                seen.add(e.lower())
                allow.append(e)
        return allow

    def fetch_once(self, limit: int = 50) -> dict:
        with self._db.session() as s:
            cfg = s.get(MailConfigRow, "main")
            ready = cfg is not None and bool(cfg.address) and cfg.secret_enc is not None
            host, port, address = (cfg.host, cfg.port, cfg.address) if cfg else ("", 0, "")
            secret_enc = cfg.secret_enc if cfg else None

        if not ready:
            result: dict = {"fetched": 0, "skipped": "not_configured"}
        elif not (allow := self._allowed_senders()):
            result = {"fetched": 0, "skipped": "no_allowed_senders"}
        else:
            try:
                secret = self._crypto.unprotect(secret_enc)
                creds = MailCreds(host=host, port=port, address=address, secret=secret)
                bills = self._fetcher.fetch_bills(creds, allow, limit=limit)
            except Exception as exc:
                self._mark(error=_short(exc))
                result = {"fetched": 0, "error": _short(exc)}
            else:
                recorded = 0
                for b in bills:
                    path = self._write(b)
                    r = self._cb.dispatch(Command(
                        name="mailbox.recordFetched",
                        payload={
                            "uid": b.uid, "sender": b.sender, "subject": b.subject,
                            "filename": b.filename, "fmt": b.fmt, "size": len(b.content),
                            "receivedAt": b.received_at, "storagePath": path,
                        },
                        correlation=f"mailfetch-{b.uid}",
                    ))
                    if not r.replayed:
                        recorded += 1
                self._mark(ok=True)
                result = {"fetched": recorded, "seen": len(bills)}

        # Read whatever is on disk into structured values (newly fetched + any still
        # pending), off the request path. A scanned image PDF becomes "needs_ocr".
        result["parsed"] = self.parse_pending().get("parsed", 0)
        return result

    def parse_pending(self, limit: int = 50) -> dict:
        """Read not-yet-read bills on disk into invoice no / totals via the BillParser,
        recording each through an idempotent command (correlation = parse-<fetchId>).

        Attachments of the SAME bill (one email = one Message-ID) are grouped, and
        only the best format is read: CSV -> Excel -> PDF. So when a distributor sends
        a CSV and a PDF of the same bill, the CSV is read instantly and the PDF is
        marked ``superseded`` (never OCR'd). A PDF only reaches OCR when it is the
        sole/only-readable format. Terminal statuses drop rows out of the pending
        set, so re-running is cheap and safe."""
        with self._db.session() as s:
            rows = s.execute(
                select(MailInboundRow.fetch_id, MailInboundRow.storage_path,
                       MailInboundRow.fmt, MailInboundRow.parse_status)
                .where(MailInboundRow.status != STATUS_DISMISSED)
            ).all()

        groups: dict[str, list] = {}
        for row in rows:
            groups.setdefault(_group_key(row.fetch_id), []).append(row)

        parsed = 0
        for grp in groups.values():
            parsed += self._parse_group(grp)
        return {"parsed": parsed}

    def _parse_group(self, grp: list) -> int:
        """Resolve one bill's attachments. Reads the best format only; a different
        format that already read the bill (or reads it now) supersedes the rest, so
        a PDF is OCR'd only when no CSV/Excel of the same bill can be read."""
        def fmt_of(r) -> str:  # noqa: ANN001
            return (r.fmt or "").lower()

        pend = [r for r in grp if r.parse_status == "pending"]
        if not pend:
            return 0
        parsed_fmts = {fmt_of(r) for r in grp if r.parse_status == "parsed"}

        # A different-format sibling already read this bill (e.g. a CSV read last
        # sweep, the PDF only just arrived) -> collapse without re-reading.
        todo = []
        for r in pend:
            if any(f != fmt_of(r) for f in parsed_fmts):
                self._record_parsed(r.fetch_id, ParsedBill(status="superseded"))
            else:
                todo.append(r)
        if not todo:
            return 0

        # Read cheapest/most-reliable format first; the first clean read is the bill.
        todo.sort(key=lambda r: _FMT_RANK.get(fmt_of(r), 9))
        results: list[tuple] = []
        for r in todo:
            res = self._parser.parse(r.storage_path or "", r.fmt or "")
            results.append((r, res))
            if res.status == "parsed":
                done = 1 if self._record_parsed(r.fetch_id, res) else 0
                # collapse the same bill's OTHER formats (never a same-format file,
                # which would be a different bill) — and don't OCR them.
                for other in todo:
                    if other.fetch_id != r.fetch_id and fmt_of(other) != fmt_of(r):
                        self._record_parsed(other.fetch_id, ParsedBill(status="superseded"))
                return done

        # Nothing read cleanly -> record each row's own honest status (needs_ocr /
        # unreadable); no collapse, so a scanned PDF still says "read by hand".
        for r, res in results:
            self._record_parsed(r.fetch_id, res)
        return 0

    def _distributor_name(self, fetch_id: str, printed: str) -> str:
        """The distributor as the shop's own master spells it. A bill from a sender the master knows
        (by email), or whose printed name matches a master entry on letters and digits, takes the
        master's name - so one distributor is never two names across the CSV, the PDF and the books."""
        try:
            master = self._qb.dispatch(Query(name="distributor.getMaster", params={})).data or []
        except Exception:
            return printed
        with self._db.session() as s:
            row = s.get(MailInboundRow, fetch_id)
            sender = (row.sender if row else "") or ""
        match = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", sender)
        address = match.group(0).lower() if match else ""
        by_email = next((d for d in master if address and str((d or {}).get("email", "")).strip().lower() == address), None)
        by_name = next((d for d in master if party_key((d or {}).get("name", "")) == party_key(printed) and printed), None)
        chosen = by_email or by_name
        return (chosen or {}).get("name") or printed

    def columns(self, fetch_id: str) -> dict:
        """The header row of a tabular bill, which attribute each column was taken for and the first rows
        beneath, so a person can confirm or correct it. Nothing is changed by asking."""
        with self._db.session() as s:
            row = s.get(MailInboundRow, fetch_id)
            path, fmt = (row.storage_path, row.fmt) if row else ("", "")
        info = self._parser.inspect(path, fmt) if hasattr(self._parser, "inspect") else None
        if info is None:
            return {"ok": False, "reason": "not_a_table"}      # a PDF or a scan has no columns to confirm
        return {"ok": True, **info, "kinds": [{"attr": a, "label": l} for a, l in LABELS.items()]}

    def apply_columns(self, fetch_id: str, headers: dict[str, str], save: bool = True) -> dict:
        """Read the bill again with the columns a person confirmed, and remember them for every later bill
        of the same export format when asked."""
        with self._db.session() as s:
            row = s.get(MailInboundRow, fetch_id)
            path, fmt = (row.storage_path, row.fmt) if row else ("", "")
        info = self._parser.inspect(path, fmt) if hasattr(self._parser, "inspect") else None
        if info is None:
            return {"ok": False, "reason": "not_a_table"}
        res = self._parser.parse_mapped(path, fmt, headers)
        if res.status != "parsed":
            return {"ok": False, "reason": "not_read", "message": "The bill cannot be read with those columns. "
                    "Choose the medicine and quantity columns at least."}
        if save:
            try:
                self._cb.dispatch(Command(name="mailbox.saveColumnMap", correlation=f"colmap-{info['fingerprint']}-{_digest(headers)}",
                                          payload={"fingerprint": info["fingerprint"], "headers": headers,
                                                   "distributor": res.distributor}))
            except Exception as exc:  # noqa: BLE001 - a refused mapping is told to the person, not raised
                return {"ok": False, "reason": "refused", "message": str(exc.args[0] if exc.args else exc)}
        self._record_parsed(fetch_id, res, suffix=f"-map-{_digest(headers)}")
        return {"ok": True, "lines": len(res.lines), "saved": save}

    def bring_in(self, fetch_id: str) -> dict:
        """Turn a read bill into a purchase invoice with an open goods receipt.

        This is the seam between the mailbox and receiving: until it runs, a parsed
        bill is only a document. Idempotent by ``bringin-<fetchId>`` — pressing the
        button twice re-opens the same receipt rather than duplicating the bill.
        """
        bill = self._qb.dispatch(Query(name="mailbox.getBillLines", params={"fetchId": fetch_id})).data or {}
        if bill.get("parseStatus") != "parsed" or not bill.get("lines"):
            return {"ok": False, "reason": "not_read"}      # nothing to take in — say so plainly

        lines = [{
            "medName": l["medName"], "orderedQty": l["qty"], "batchNo": l["batchNo"],
            "exp": _iso_expiry(l["exp"]), "mrp": l["mrp"], "rate": l["rate"],
            "freeQty": l.get("free", 0), "taxable": l.get("taxable", 0), "hsn": l.get("hsn", ""),
            "productCode": l.get("productCode", ""), "mfr": l.get("mfr", ""),
            **({"gstRateBps": l["gstBps"]} if l.get("gstBps") else {}),
        } for l in bill["lines"]]

        inv = self._cb.dispatch(Command(
            name="receiving.importInvoice", correlation=f"bringin-{fetch_id}",
            payload={"distributor": self._distributor_name(fetch_id, bill.get("distributor", "")),
                     "invoiceNo": bill.get("invoiceNo", ""),
                     "date": _iso_date(bill.get("date", "")) or self._clock.wall_iso()[:10],
                     "source": "mail", "lines": lines, "provisional": True,
                     "vendorGstin": bill.get("vendorGstin", ""), "buyerGstin": bill.get("buyerGstin", "")},
        ))
        invoice_id = inv.result["invoiceId"]
        rcpt = self._cb.dispatch(Command(
            name="receiving.openReceipt", correlation=f"bringin-rcpt-{fetch_id}",
            payload={"invoiceId": invoice_id},
        ))
        self._cb.dispatch(Command(
            name="mailbox.markBroughtIn", correlation=f"bringin-mark-{fetch_id}",
            payload={"fetchId": fetch_id, "outcome": "brought_in"},
        ))
        return {"ok": True, "invoiceId": invoice_id, "receiptId": rcpt.result["receiptId"],
                "lines": len(lines)}

    def _record_parsed(self, fetch_id: str, res: ParsedBill, suffix: str = "") -> bool:
        r = self._cb.dispatch(Command(
            name="mailbox.recordParsed",
            payload={
                "fetchId": fetch_id, "status": res.status, "distributor": res.distributor,
                "invoiceNo": res.invoice_no, "date": res.date, "totalItems": res.total_items,
                "billValue": res.bill_value, "lineCount": len(res.lines),
                "lines": [
                    {"medName": l.name, "batchNo": l.batch, "exp": l.exp, "pack": l.pack,
                     "qty": l.qty, "mrp": l.mrp, "rate": l.rate, "amount": l.amount,
                     "free": l.free, "taxable": l.taxable, "gstBps": l.gst_bps, "hsn": l.hsn,
                     "productCode": l.product_code, "mfr": l.mfr}
                    for l in res.lines
                ],
                "vendorGstin": res.vendor_gstin, "buyerGstin": res.buyer_gstin, "warnings": res.warnings,
            },
            correlation=f"parse-{fetch_id}{suffix}",
        ))
        return not r.replayed

    def _write(self, b) -> str:  # noqa: ANN001
        safe = _SAFE.sub("_", f"{b.uid}_{b.filename}")[:180]
        path = os.path.join(self._dir, safe)
        try:
            with open(path, "wb") as f:
                f.write(b.content)
        except Exception:
            return ""
        return path

    def _mark(self, ok: bool = False, error: str = "") -> None:
        with self._db.begin() as s:
            cfg = s.get(MailConfigRow, "main")
            if cfg is None:
                return
            if ok:
                cfg.last_fetch_at = self._clock.wall_iso()
                cfg.last_error = ""
            if error:
                cfg.last_error = error
