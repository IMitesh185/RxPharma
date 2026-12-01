import { useCallback, useEffect, useState } from "react";
import { bringInBill, fetchMailbox, newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { BillLinesView, DistributorMaster, MailInboundView, MailStatusView, PlacedOrder } from "../types";
import { ColumnsPanel } from "../components/ColumnsPanel";
import { BillCheck } from "./BillCheck";

type PaperLineDraft = {
  medId: string;
  medName: string;
  orderedQty: string;
  freeQty: string;
  batchNo: string;
  exp: string;
  rateRs: string;
  mrpRs: string;
};

const FMT_LABEL: Record<string, string> = { pdf: "PDF", xls: "XLSX", csv: "CSV" };

// A bill that was brought in and is being checked against the goods (receiving.getOpenReceipts).
type OpenReceipt = {
  receiptId: string; invoiceId: string; status: string; invoiceNo: string; distributor: string;
  date: string; lineCount: number; checkedCount: number;
};
const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

// Non-parsed states shown under the invoice/file name — a scanned image PDF has no
// text to read, so it says so plainly instead of showing a fabricated total.
const PARSE_HINT: Record<string, string> = {
  pending: "reading\u2026",
  needs_ocr: "scanned \u2014 read by hand",
  unreadable: "couldn\u2019t read",
};
const PARSE_TITLE: Record<string, string> = {
  pending: "Reading the bill\u2026",
  needs_ocr: "This bill is a scanned image with no text layer \u2014 it needs OCR or manual entry.",
  unreadable: "This file couldn\u2019t be read into lines.",
};

// The distributor is read from the bill itself (its named issuer), not the mailbox
// it arrived from. Blank until the bill is read (e.g. a scanned PDF needing OCR).
function distributorLabel(b: { distributor?: string }): string {
  return (b.distributor || "").trim() || "\u2014";
}

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

function fmtWhen(iso: string): string {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

// Receiving import · Stage 1 — connect a Gmail mailbox and auto-collect the
// distributor bills it holds into a "bills to bring in" queue. Reading a bill
// into structured lines is the next slice; here we only fetch + list.
export function MailImport() {
  const [status, setStatus] = useState<MailStatusView | null>(null);
  const [inbound, setInbound] = useState<MailInboundView[]>([]);
  const [editing, setEditing] = useState(false);
  const [showSenders, setShowSenders] = useState(false);
  const [address, setAddress] = useState("");
  const [appPassword, setAppPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [distributors, setDistributors] = useState<DistributorMaster[]>([]);
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [preview, setPreview] = useState<BillLinesView | null>(null);
  const [previewOf, setPreviewOf] = useState<MailInboundView | null>(null);
  const [checking, setChecking] = useState<string | null>(null);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [open, setOpen] = useState<OpenReceipt[]>([]);
  const [paperOpen, setPaperOpen] = useState(false);
  const [placedPos, setPlacedPos] = useState<PlacedOrder[]>([]);
  const [paperForm, setPaperForm] = useState({
    distributor: "",
    invoiceNo: "",
    date: new Date().toISOString().slice(0, 10),
    lines: [{ medId: "", medName: "", orderedQty: "10", freeQty: "0", batchNo: "", exp: "", rateRs: "", mrpRs: "" }] as PaperLineDraft[],
  });

  const refresh = useCallback(async () => {
    try {
      const [st, inb, dist] = await Promise.all([
        runQuery<MailStatusView>({ name: "mailbox.getStatus", params: {} }),
        runQuery<MailInboundView[]>({ name: "mailbox.getInbound", params: {} }),
        runQuery<DistributorMaster[]>({ name: "distributor.getMaster", params: {} }),
      ]);
      setStatus(st.data);
      setInbound(inb.data);
      setDistributors(dist.data);
    } catch {
      /* backend not up yet — the drop-zone remains the fallback */
    }
    try {
      const r = await runQuery<OpenReceipt[]>({ name: "receiving.getOpenReceipts", params: {} });
      setOpen(Array.isArray(r.data) ? r.data : []);
    } catch { /* the list of bills being checked is a convenience */ }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 10000);      // background sweep lands here every ~30s
    return () => clearInterval(t);
  }, [refresh]);

  useEffect(() => {
    if (!previewOf) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closePreview();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [previewOf]);

  async function fetchNow() {
    setBusy(true);
    try {
      const r = await fetchMailbox();
      if (r.error) setMsg("Mailbox error: " + r.error);
      else if (r.skipped) setMsg("Connect a mailbox first.");
      else setMsg(`Checked inbox \u2014 ${r.fetched} new bill${r.fetched === 1 ? "" : "s"}.`);
      await refresh();
    } catch (e) {
      setMsg(describe(e));
    } finally {
      setBusy(false);
    }
  }

  async function connect() {
    if (!address.trim() || !appPassword.trim()) {
      setMsg("Enter your Gmail address and app password.");
      return;
    }
    setBusy(true);
    setMsg("");
    try {
      await sendCommand({
        name: "mailbox.configure",
        payload: { address: address.trim(), appPassword },
        correlation: newCorrelation(),
      });
      setAppPassword("");                        // never keep the secret in memory
      setEditing(false);
      setMsg("Connected \u2014 checking your inbox\u2026");
      await fetchNow();
    } catch (e) {
      setMsg("Couldn't connect: " + describe(e));
    } finally {
      setBusy(false);
    }
  }

  async function dismiss(fetchId: string) {
    try {
      await sendCommand({
        name: "mailbox.markBroughtIn",
        payload: { fetchId, outcome: "dismissed" },
        correlation: newCorrelation(),
      });
      await refresh();
    } catch (e) {
      setMsg(describe(e));
    }
  }

  // Verify opens what was read off the bill first — nothing reaches stock until the
  // pharmacist has seen it, so this preview IS the gate.
  async function verify(b: MailInboundView) {
    setMsg("");
    setPreviewOf(b);
    setPreview(null);
    try {
      const r = await runQuery<BillLinesView>({
        name: "mailbox.getBillLines",
        params: { fetchId: b.fetchId },
      });
      setPreview(r.data);
    } catch (e) {
      setPreviewOf(null);
      setMsg(describe(e));
    }
  }

  function closePreview() {
    setPreviewOf(null);
    setPreview(null);
    setColumnsOpen(false);
  }

  // Take the bill into receiving and go straight to checking it against the
  // cartons — the bill is a claim until the goods confirm it.
  async function bringIn() {
    if (!previewOf) return;
    setBusy(true);
    try {
      const r = await bringInBill(previewOf.fetchId);
      if (!r.ok || !r.receiptId) {
        setMsg("This bill hasn't been read yet, so there is nothing to bring in.");
        return;
      }
      closePreview();
      setChecking(r.receiptId);
      await refresh();
    } catch (e) {
      setMsg(describe(e));
    } finally {
      setBusy(false);
    }
  }

  async function addSender() {
    if (!newName.trim() || !newEmail.trim()) {
      setMsg("Pick a distributor and enter its bill email.");
      return;
    }
    try {
      await sendCommand({ name: "distributor.upsert", payload: { name: newName.trim(), email: newEmail.trim() }, correlation: newCorrelation() });
      setNewName("");
      setNewEmail("");
      await refresh();
    } catch (e) {
      setMsg(describe(e));
    }
  }

  async function removeSender(name: string) {
    try {
      await sendCommand({ name: "distributor.upsert", payload: { name, email: "" }, correlation: newCorrelation() });
      await refresh();
    } catch (e) {
      setMsg(describe(e));
    }
  }

  async function openPaperBillDrawer() {
    setPaperOpen(true);
    try {
      const r = await runQuery<PlacedOrder[]>({ name: "order.getPlaced", params: {} });
      setPlacedPos(Array.isArray(r.data) ? r.data : []);
    } catch {
      setPlacedPos([]);
    }
  }

  function prefillFromPo(po: PlacedOrder) {
    setPaperForm({
      distributor: po.distributor,
      invoiceNo: "",
      date: new Date().toISOString().slice(0, 10),
      lines: po.lines.map((l) => ({
        medId: l.medId,
        medName: l.name,
        orderedQty: String(l.strips),
        freeQty: "0",
        batchNo: "",
        exp: "",
        rateRs: l.perStripCost ? (l.perStripCost / 100).toFixed(2) : "",
        mrpRs: l.mrp ? (l.mrp / 100).toFixed(2) : "",
      })),
    });
  }

  async function submitPaperBill() {
    if (!paperForm.distributor.trim() || !paperForm.invoiceNo.trim()) {
      setMsg("Enter distributor name and invoice number from the physical bill.");
      return;
    }
    const validLines = paperForm.lines.filter((l) => l.medName.trim());
    if (validLines.length === 0) {
      setMsg("Add at least one medicine line from the physical bill.");
      return;
    }
    setBusy(true);
    try {
      const imp = await sendCommand({
        name: "receiving.importInvoice",
        payload: {
          distributor: paperForm.distributor.trim(),
          invoiceNo: paperForm.invoiceNo.trim(),
          date: paperForm.date,
          source: "manual",
          lines: validLines.map((l) => ({
            medId: l.medId,
            medName: l.medName.trim(),
            orderedQty: Math.max(0, Number(l.orderedQty) || 0),
            freeQty: Math.max(0, Number(l.freeQty) || 0),
            batchNo: l.batchNo.trim(),
            exp: l.exp.trim(),
            rate: Math.round((Number(l.rateRs) || 0) * 100),
            mrp: Math.round((Number(l.mrpRs) || 0) * 100),
          })),
        },
        correlation: newCorrelation(),
      });
      const invoiceId = String(imp.result.invoiceId);
      const rcpt = await sendCommand({
        name: "receiving.openReceipt",
        payload: { invoiceId },
        correlation: newCorrelation(),
      });
      setPaperOpen(false);
      setChecking(String(rcpt.result.receiptId));
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    } finally {
      setBusy(false);
    }
  }

  const connected = status?.configured ?? false;
  const showForm = editing || !connected;
  const senders = distributors.filter((d) => (d.email ?? "").trim() !== "");
  const sendersOpen = showSenders || senders.length === 0;

  return (
    <section className="mail">
      <div className="mail__chans">
        <div className={"mail__chan" + (connected && !status?.lastError ? "" : " mail__chan--off")}>
          <span className={"mail__dot" + (connected ? (status?.lastError ? " mail__dot--err" : "") : " mail__dot--off")} />
          <b>Email</b>
          <span className="mail__chanmeta">
            {connected
              ? (status?.lastError
                  ? <span className="mail__err">{status.lastError}</span>
                  : <>{status?.address} &middot; {status?.lastFetchAt ? `last checked ${fmtWhen(status.lastFetchAt)}` : "not checked yet"}</>)
              : "Not connected"}
          </span>
          {status && !status.encrypted && <span className="mail__warn">not encrypted</span>}
        </div>
        <div className="mail__chan mail__chan--off">
          <span className="mail__dot mail__dot--off" />
          <b>WhatsApp</b>
          <span className="mail__chanmeta">Not connected yet</span>
        </div>
        <div className="mail__chanacts">
          {connected && !showForm && <button className="btn btn--sm" onClick={fetchNow} disabled={busy}>Check now</button>}
          {connected && !showForm && <button className="btn btn--sm btn--ghost" onClick={() => setEditing(true)}>Change</button>}
          <button className="btn btn--sm btn--ghost" onClick={() => setShowSenders((v) => !v)}>Manage senders</button>
          <button className="btn btn--sm btn--primary" onClick={() => void openPaperBillDrawer()}>+ Enter paper bill</button>
        </div>
      </div>

      {showForm && (
        <div className="mail__connect">
          <label className="mail__field">
            <span>Gmail address</span>
            <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="yourshop@gmail.com" autoComplete="off" spellCheck={false} />
          </label>
          <label className="mail__field">
            <span>App password</span>
            <input type="password" value={appPassword} onChange={(e) => setAppPassword(e.target.value)} placeholder="16-character app password" autoComplete="off" />
          </label>
          <div className="mail__connectfoot">
            <button className="btn btn--primary btn--sm" onClick={connect} disabled={busy}>Connect</button>
            {connected && (
              <button className="btn btn--sm btn--ghost" onClick={() => { setEditing(false); setAppPassword(""); }}>Cancel</button>
            )}
            <span className="mail__hint">
              In Google: Account &rsaquo; Security &rsaquo; 2-Step Verification &rsaquo; App passwords. Stored encrypted on this PC; we only ever read mail.
            </span>
          </div>
        </div>
      )}

      {sendersOpen && (
        <div className="mail__senders">
          <div className="mail__sendershd">
            <b>Only fetch bills from these distributors</b>
            <span className="mail__sendersnote">Nothing else in your inbox is ever read or downloaded.</span>
          </div>
          {senders.length === 0 ? (
            <div className="mail__sendersempty">No senders yet &mdash; add a distributor&rsquo;s bill email. Until you do, nothing is fetched.</div>
          ) : (
            <div className="mail__senderlist">
              {senders.map((d) => (
                <span key={d.name} className="mail__sender">
                  <b>{d.name}</b>
                  <small>{d.email}</small>
                  <button className="mail__senderx" title="Remove" onClick={() => removeSender(d.name)}>&times;</button>
                </span>
              ))}
            </div>
          )}
          <div className="mail__senderadd">
            <input list="rx-distributors" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Distributor name" />
            <datalist id="rx-distributors">
              {distributors.map((d) => <option key={d.name} value={d.name} />)}
            </datalist>
            <input value={newEmail} onChange={(e) => setNewEmail(e.target.value)} placeholder="bills@distributor.com or @distributor.com" autoComplete="off" spellCheck={false} />
            <button className="btn btn--sm" onClick={addSender}>Add</button>
          </div>
        </div>
      )}

      {open.length > 0 && (
        <div className="mail__box">
          <div className="mail__boxhd">
            <h3 className="mail__title">Bills being checked</h3>
            <span className="mail__count">{open.length}</span>
            <span className="mail__note">goods not added to stock yet</span>
          </div>
          <div className="mail__tablewrap">
            <table className="mail__table">
              <tbody>
                {open.map((r) => (
                  <tr key={r.receiptId}>
                    <td><span className="mail__file">{r.invoiceNo || "Bill"}</span></td>
                    <td className="mail__dist">{r.distributor || "\u2014"}</td>
                    <td className="mail__c">{r.checkedCount} / {r.lineCount}</td>
                    <td className="mail__r">
                      <button className="btn btn--primary btn--sm" onClick={() => setChecking(r.receiptId)}>Resume</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="mail__box">
        <div className="mail__boxhd">
          <h3 className="mail__title">Bills from Email &amp; WhatsApp</h3>
          <span className="mail__count">{inbound.length}</span>
          <span className="mail__note">verify to add to stock</span>
        </div>
        {inbound.length === 0 ? (
          <div className="mail__empty">No bills yet. New distributor bills arrive here automatically.</div>
        ) : (
          <div className="mail__tablewrap">
            <table className="mail__table">
              <thead>
                <tr>
                  <th>Invoice / file</th>
                  <th>Distributor</th>
                  <th className="mail__c">Total items</th>
                  <th className="mail__r">Bill value</th>
                  <th className="mail__r" aria-label="Action" />
                </tr>
              </thead>
              <tbody>
                {inbound.map((b) => (
                  <tr key={b.fetchId}>
                    <td>
                      <span className="mail__inv">
                        <span className={"mail__fmt mail__fmt--" + b.fmt}>{FMT_LABEL[b.fmt] ?? b.fmt.toUpperCase()}</span>
                        <span className="mail__file">{b.invoiceNo || b.filename}</span>
                      </span>
                      {b.parseStatus !== "parsed" && (
                        <span className={"mail__pstatus mail__pstatus--" + b.parseStatus} title={PARSE_TITLE[b.parseStatus] ?? ""}>
                          {PARSE_HINT[b.parseStatus] ?? b.parseStatus}
                        </span>
                      )}
                    </td>
                    <td className="mail__dist">{distributorLabel(b)}</td>
                    <td className="mail__c">{b.parseStatus === "parsed" && b.totalItems ? b.totalItems : <span className="mail__pend">&mdash;</span>}</td>
                    <td className="mail__r">{b.parseStatus === "parsed" && b.billValue ? money(b.billValue) : <span className="mail__pend">&mdash;</span>}</td>
                    <td className="mail__r">
                      <span className="mail__act">
                        <button className="btn btn--primary btn--sm" onClick={() => verify(b)}>Verify &rsaquo;</button>
                        <button className="btn btn--sm btn--ghost" onClick={() => dismiss(b.fetchId)}>Dismiss</button>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {msg && <div className="mail__msg">{msg}</div>}

      {previewOf && (
        <>
          <div className="dist__overlay" onClick={closePreview} />
          <aside className="drawer drawer--wide mail__pv" role="dialog" aria-label="What this bill says">
            <div className="drawer__head">
              <div>
                <h3 className="mail__pvtitle">{preview?.invoiceNo || previewOf.invoiceNo || previewOf.filename}</h3>
                <div className="mail__pvsub">{distributorLabel(preview ?? previewOf)}</div>
              </div>
              <button className="btn btn--sm btn--ghost" onClick={closePreview}>Close</button>
            </div>

            {!preview ? (
              <div className="mail__pvempty">Reading&hellip;</div>
            ) : columnsOpen && previewOf ? (
              <ColumnsPanel fetchId={previewOf.fetchId} onCancel={() => setColumnsOpen(false)}
                onDone={() => { setColumnsOpen(false); void verify(previewOf); }} />
            ) : preview.lines.length === 0 ? (
              <div className="mail__pvempty">
                {preview.parseStatus === "parsed"
                  ? "This bill was read, but its medicines could not be picked out of the page. It needs to be entered by hand."
                  : "This bill hasn\u2019t been read yet, so there is nothing to show. A scanned photo can take a moment, or may need entering by hand."}
                {previewOf?.fmt !== "pdf" && (
                  <> <button className="btn btn--sm" onClick={() => setColumnsOpen(true)}>Check the columns</button></>
                )}
              </div>
            ) : (
              <>
                <div className="mail__pvbody">
                  <table className="mail__pvtable">
                    <thead>
                      <tr>
                        <th className="mail__c">Qty</th>
                        <th>Medicine</th>
                        <th>Pack</th>
                        <th>Batch</th>
                        <th className="mail__c">Expiry</th>
                        <th className="mail__r">MRP</th>
                        <th className="mail__r">Rate</th>
                        <th className="mail__r">Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.lines.map((l, i) => (
                        <tr key={i}>
                          <td className="mail__c mail__qty">{l.qty || <span className="mail__pend">?</span>}</td>
                          <td className="mail__med">{l.medName}</td>
                          <td className="mail__packcell">{l.pack || <span className="mail__pend">&mdash;</span>}</td>
                          <td className="mail__batch">{l.batchNo || <span className="mail__pend">&mdash;</span>}</td>
                          <td className="mail__c">{l.exp || <span className="mail__pend">&mdash;</span>}</td>
                          <td className="mail__r">{l.mrp ? money(l.mrp) : <span className="mail__pend">&mdash;</span>}</td>
                          <td className="mail__r">{l.rate ? money(l.rate) : <span className="mail__pend">&mdash;</span>}</td>
                          <td className="mail__r">{l.amount ? money(l.amount) : <span className="mail__pend">&mdash;</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="mail__pvfoot">
                  <span className="mail__pvtot">
                    {preview.lines.length} medicine{preview.lines.length === 1 ? "" : "s"}
                    {" \u00b7 "}{preview.totalItems || preview.lines.reduce((s, l) => s + l.qty, 0)} items
                  </span>
                  <span className="mail__pvvalue">{money(preview.billValue)}</span>
                  <button className="btn btn--primary btn--sm mail__pvgo" disabled={busy} onClick={bringIn}>
                    Check against the goods &rsaquo;
                  </button>
                </div>
                {previewOf?.fmt !== "pdf" && (
                  <div className="mail__pvnote">
                    <button className="btn btn--sm btn--ghost" onClick={() => setColumnsOpen(true)}>Check the columns of this bill</button>
                  </div>
                )}
                {!!preview.warnings?.length && (
                  <ul className="mail__pvwarn" role="note">
                    {preview.warnings.map((w) => <li key={w}>{w}</li>)}
                  </ul>
                )}
                <div className="mail__pvnote">
                  This is what the bill says &mdash; it is not in stock yet. Next you check it
                  against what actually arrived, batch by batch.
                </div>
              </>
            )}
          </aside>
        </>
      )}

      {paperOpen && (
        <>
          <div className="dist__overlay" onClick={() => setPaperOpen(false)} />
          <aside className="drawer drawer--wide" role="dialog" aria-label="Enter physical purchase bill">
            <div className="drawer__head">
              <div>
                <b>Receive goods against a physical purchase invoice</b>
                <div className="muted">Prefill from a sent Purchase Order or enter the distributor&rsquo;s paper bill, then verify each batch.</div>
              </div>
              <button className="btn btn--sm btn--ghost" onClick={() => setPaperOpen(false)}>Close</button>
            </div>
            <div className="drawer__body">
              {placedPos.length > 0 && (
                <div style={{ marginBottom: "12px", padding: "8px 10px", background: "var(--surface-2, #f8f6f0)", borderRadius: "6px" }}>
                  <small className="muted">Awaiting Purchase Orders (click to prefill ordered medicines &amp; rates):</small>
                  <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", marginTop: "4px" }}>
                    {placedPos.map((po) => (
                      <button key={po.poId} className="btn btn--sm" onClick={() => prefillFromPo(po)}>
                        {po.distributor} ({po.itemCount} items · {money(po.total)})
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginBottom: "10px" }}>
                <label style={{ flex: 2 }}>
                  Distributor
                  <input
                    list="rx-distributors"
                    value={paperForm.distributor}
                    onChange={(e) => setPaperForm({ ...paperForm, distributor: e.target.value })}
                    placeholder="e.g. Kamal Medico"
                  />
                </label>
                <label style={{ flex: 1 }}>
                  Invoice number
                  <input
                    value={paperForm.invoiceNo}
                    onChange={(e) => setPaperForm({ ...paperForm, invoiceNo: e.target.value })}
                    placeholder="e.g. INV-204"
                  />
                </label>
                <label style={{ flex: 1 }}>
                  Invoice date
                  <input
                    type="date"
                    value={paperForm.date}
                    onChange={(e) => setPaperForm({ ...paperForm, date: e.target.value })}
                  />
                </label>
              </div>
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Medicine</th>
                    <th>Billed strips</th>
                    <th>Free</th>
                    <th>Batch</th>
                    <th>Expiry</th>
                    <th>Purchase Rate (₹)</th>
                    <th>MRP (₹)</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {paperForm.lines.map((ln, idx) => (
                    <tr key={idx}>
                      <td>
                        <input
                          value={ln.medName}
                          placeholder="e.g. Dolo 650"
                          onChange={(e) => setPaperForm({
                            ...paperForm,
                            lines: paperForm.lines.map((x, j) => (j === idx ? { ...x, medName: e.target.value } : x)),
                          })}
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          min={0}
                          value={ln.orderedQty}
                          onChange={(e) => setPaperForm({
                            ...paperForm,
                            lines: paperForm.lines.map((x, j) => (j === idx ? { ...x, orderedQty: e.target.value } : x)),
                          })}
                          style={{ width: "64px" }}
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          min={0}
                          value={ln.freeQty}
                          onChange={(e) => setPaperForm({
                            ...paperForm,
                            lines: paperForm.lines.map((x, j) => (j === idx ? { ...x, freeQty: e.target.value } : x)),
                          })}
                          style={{ width: "54px" }}
                        />
                      </td>
                      <td>
                        <input
                          value={ln.batchNo}
                          placeholder="Batch no"
                          onChange={(e) => setPaperForm({
                            ...paperForm,
                            lines: paperForm.lines.map((x, j) => (j === idx ? { ...x, batchNo: e.target.value } : x)),
                          })}
                          style={{ width: "100px" }}
                        />
                      </td>
                      <td>
                        <input
                          type="date"
                          value={ln.exp}
                          onChange={(e) => setPaperForm({
                            ...paperForm,
                            lines: paperForm.lines.map((x, j) => (j === idx ? { ...x, exp: e.target.value } : x)),
                          })}
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          step="0.01"
                          min={0}
                          value={ln.rateRs}
                          placeholder="Rate"
                          onChange={(e) => setPaperForm({
                            ...paperForm,
                            lines: paperForm.lines.map((x, j) => (j === idx ? { ...x, rateRs: e.target.value } : x)),
                          })}
                          style={{ width: "80px" }}
                        />
                      </td>
                      <td>
                        <input
                          type="number"
                          step="0.01"
                          min={0}
                          value={ln.mrpRs}
                          placeholder="MRP"
                          onChange={(e) => setPaperForm({
                            ...paperForm,
                            lines: paperForm.lines.map((x, j) => (j === idx ? { ...x, mrpRs: e.target.value } : x)),
                          })}
                          style={{ width: "80px" }}
                        />
                      </td>
                      <td>
                        {paperForm.lines.length > 1 && (
                          <button
                            className="btn btn--sm btn--ghost"
                            onClick={() => setPaperForm({ ...paperForm, lines: paperForm.lines.filter((_, j) => j !== idx) })}
                          >
                            &times;
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "10px" }}>
                <button
                  className="btn btn--sm"
                  onClick={() => setPaperForm({
                    ...paperForm,
                    lines: [...paperForm.lines, { medId: "", medName: "", orderedQty: "10", freeQty: "0", batchNo: "", exp: "", rateRs: "", mrpRs: "" }],
                  })}
                >
                  + Add another line
                </button>
                <button className="btn btn--sm btn--primary" disabled={busy} onClick={() => void submitPaperBill()}>
                  Import &amp; check goods &rsaquo;
                </button>
              </div>
            </div>
          </aside>
        </>
      )}

      {checking && (
        <BillCheck
          receiptId={checking}
          onClose={() => { setChecking(null); refresh(); }}
          onAccepted={(n) => {
            setChecking(null);
            setMsg(`Added to stock \u2014 ${n} batch${n === 1 ? "" : "es"} now on the shelf.`);
            refresh();
          }}
        />
      )}
    </section>
  );
}
