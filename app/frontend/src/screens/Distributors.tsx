import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type {
  DistributorAccountView,
  DistributorBillView,
  DistributorDirectoryView,
  InvoiceView,
} from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

const PAY_METHODS: { id: string; label: string }[] = [
  { id: "cheque", label: "Cheque" },
  { id: "cash", label: "Cash" },
  { id: "upi", label: "UPI" },
];
const methodLabel = (m: string) => PAY_METHODS.find((x) => x.id === m)?.label ?? m;
// The reference field is a cheque number for cheques, a transaction ref for UPI.
const refLabel = (m: string) => (m === "cheque" ? "Cheque number" : m === "upi" ? "UPI reference" : "Reference");

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function shortDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso || "\u2014";
  return `${Number(m[3])} ${MONTHS[Number(m[2]) - 1] ?? m[2]} ${m[1]}`;
}

// accepted = goods are in and now a payable; imported/verified = still arriving.
function statusLabel(status: string): string {
  return status === "accepted" ? "Received" : status === "verified" ? "Checking" : "Arriving";
}

type BillFilter = "unpaid" | "paid" | null;
const FILTERS: Exclude<BillFilter, null>[] = ["unpaid", "paid"];
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

const isPayable = (b: DistributorBillView) => b.status === "accepted" && !b.paid;

// No filter = every bill, unpaid first then paid (still-arriving bills last).
// A chip narrows to just that set; clicking it again clears back to this default.
function matchesFilter(b: DistributorBillView, filter: Exclude<BillFilter, null>): boolean {
  return filter === "paid" ? b.paid : isPayable(b);
}
function billRank(b: DistributorBillView): number {
  if (isPayable(b)) return 0;   // unpaid
  if (b.paid) return 1;         // paid
  return 2;                     // still arriving (no outstanding yet)
}
const todayIso = () => new Date().toISOString().slice(0, 10);

// Buy & Stock · Distributors — the supplier side of the shop. The landing lists
// every distributor, what I owe them (the sum of their unpaid bills) and their
// latest purchase bill, with a pinned grand total. Open one to see its bills:
// each is simply Paid or Unpaid and the pharmacist chooses which to pay — one, a
// clubbed selection, or all — recording how (cheque/cash/UPI), when, and a cheque
// number. A bounced cheque moves a bill back to Unpaid and adds a penalty.
export function Distributors() {
  const [dir, setDir] = useState<DistributorDirectoryView | null>(null);
  const [account, setAccount] = useState<DistributorAccountView | null>(null);
  const [mode, setMode] = useState<"directory" | "account">("directory");
  const [filter, setFilter] = useState<BillFilter>(null);
  const [bill, setBill] = useState<InvoiceView | null>(null);
  const [msg, setMsg] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [payOpen, setPayOpen] = useState(false);
  const [payTargets, setPayTargets] = useState<string[]>([]);
  const [payMethod, setPayMethod] = useState("cheque");
  const [payDate, setPayDate] = useState(todayIso());
  const [payRef, setPayRef] = useState("");
  const [reopen, setReopen] = useState<DistributorBillView | null>(null);
  const [penalty, setPenalty] = useState("");
  const [reason, setReason] = useState("");
  const [infoOpen, setInfoOpen] = useState(false);
  const [info, setInfo] = useState<{ phones: string[]; email: string; pan: string; gst: string; dl: string }>(
    { phones: [""], email: "", pan: "", gst: "", dl: "" });

  const refreshDirectory = useCallback(async () => {
    try {
      const r = await runQuery<DistributorDirectoryView>({ name: "distributor.getDirectory", params: {} });
      setDir(r.data);
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refreshDirectory();
    const t = setInterval(refreshDirectory, 5000);
    return () => clearInterval(t);
  }, [refreshDirectory]);

  const refreshAccount = useCallback(async (name: string) => {
    const r = await runQuery<DistributorAccountView>({ name: "distributor.getAccount", params: { distributor: name } });
    setAccount(r.data);
  }, []);

  const openAccount = useCallback(async (name: string) => {
    try {
      await refreshAccount(name);
      setFilter(null);
      setPayOpen(false);
      setReopen(null);
      setSelected(new Set());
      setMode("account");
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }, [refreshAccount]);

  const openBill = useCallback(async (invoiceId: string) => {
    if (!invoiceId) return;
    try {
      const r = await runQuery<InvoiceView | null>({ name: "receiving.getInvoice", params: { id: invoiceId } });
      if (r.data) setBill(r.data);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }, []);

  function backToDirectory() {
    setMode("directory");
    setAccount(null);
    setPayOpen(false);
    setReopen(null);
    setSelected(new Set());
    refreshDirectory();
  }

  function toggleSelect(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  const unpaidBills = account?.bills.filter(isPayable) ?? [];

  function openPayFor(ids: string[]) {
    if (!account || ids.length === 0) return;
    setPayTargets(ids);
    setPayMethod("cheque");
    setPayDate(todayIso());
    setPayRef("");
    setReopen(null);
    setPayOpen(true);
  }

  async function submitPayment() {
    if (!account || payTargets.length === 0) return;
    try {
      await sendCommand({
        name: "payments.settleBills",
        payload: { distributor: account.distributor, invoiceIds: payTargets, method: payMethod, paidAt: payDate, reference: payRef.trim() },
        correlation: newCorrelation(),
      });
      setPayOpen(false);
      setSelected(new Set());
      setMsg(`Marked ${payTargets.length} bill${payTargets.length === 1 ? "" : "s"} paid (${methodLabel(payMethod)}).`);
      await refreshAccount(account.distributor);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  function openReopen(b: DistributorBillView) {
    setPayOpen(false);
    setReopen(b);
    setPenalty("");
    setReason("");
  }

  async function submitReopen() {
    if (!account || !reopen) return;
    const p = penalty.trim() ? Math.round(parseFloat(penalty) * 100) : 0;
    if (!Number.isFinite(p) || p < 0) { setMsg("Enter a valid penalty (or leave it blank)."); return; }
    try {
      await sendCommand({
        name: "payments.reopenBill",
        payload: { invoiceId: reopen.invoiceId, penalty: p, reason: reason.trim() },
        correlation: newCorrelation(),
      });
      setReopen(null);
      setMsg(`${reopen.invoiceNo} moved back to Unpaid${p > 0 ? " + " + money(p) + " charge" : ""}.`);
      await refreshAccount(account.distributor);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  function openInfo() {
    if (!account) return;
    setInfo({
      phones: account.phones && account.phones.length ? account.phones : [""],
      email: account.email ?? "",
      pan: account.pan ?? "",
      gst: account.gst ?? "",
      dl: account.dl ?? "",
    });
    setInfoOpen(true);
  }

  async function saveInfo() {
    if (!account) return;
    const phones = info.phones.map((p) => p.trim()).filter(Boolean);
    try {
      await sendCommand({
        name: "distributor.upsert",
        payload: { name: account.distributor, phones, email: info.email.trim(), pan: info.pan.trim(), gst: info.gst.trim(), dl: info.dl.trim() },
        correlation: newCorrelation(),
      });
      setInfoOpen(false);
      await refreshAccount(account.distributor);
      setMsg("Saved distributor details.");
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  const selectedTotal = (account?.bills ?? [])
    .filter((b) => selected.has(b.invoiceId)).reduce((s, b) => s + b.outstanding, 0);
  const payTotal = (account?.bills ?? [])
    .filter((b) => payTargets.includes(b.invoiceId)).reduce((s, b) => s + b.outstanding, 0);

  const sortedBills = [...(account?.bills ?? [])].sort((a, b) => billRank(a) - billRank(b) || (a.date < b.date ? 1 : -1));
  const bills = filter ? sortedBills.filter((b) => matchesFilter(b, filter)) : sortedBills;

  return (
    <div className="dist">
      {mode === "directory" ? (
        <>
          <div className="dist__head">
            <h2>Distributors</h2>
            <span className="muted">{dir ? `${dir.rows.length} supplier${dir.rows.length === 1 ? "" : "s"}` : "loading\u2026"}</span>
            <span className="status">{msg}</span>
          </div>
          <section className="dist__panel">
            <div className="dist__scroll">
              <table className="tbl tbl--flush dist__table">
                <thead>
                  <tr>
                    <th>Distributor name</th>
                    <th>Last purchase bill</th>
                    <th className="ta-right">I owe</th>
                  </tr>
                </thead>
                <tbody>
                  {dir?.rows.map((r) => (
                    <tr key={r.name} className="dist__row" onClick={() => openAccount(r.name)}>
                      <td>
                        <b>{r.name}</b>
                        {r.billCount > 0 && <small className="muted"> {r.billCount} bill{r.billCount === 1 ? "" : "s"}</small>}
                      </td>
                      <td>
                        {r.lastBillId ? (
                          <button className="dist__billlink" onClick={(e) => { e.stopPropagation(); openBill(r.lastBillId); }}>
                            &#9636; {r.lastBillNo} <small>&middot; {shortDate(r.lastBillDate)}</small>
                          </button>
                        ) : (
                          <span className="muted">&mdash;</span>
                        )}
                      </td>
                      <td className="ta-right dist__owe">
                        {r.owed > 0 ? money(r.owed) : <span className="muted">clear</span>}
                      </td>
                    </tr>
                  ))}
                  {dir && dir.rows.length === 0 && <tr><td colSpan={3} className="muted">No distributors yet.</td></tr>}
                </tbody>
              </table>
            </div>
            <footer className="dist__total">
              <span>Total I owe</span>
              <b>{money(dir?.totalOwed ?? 0)}</b>
            </footer>
          </section>
        </>
      ) : (
        <>
          <div className="dist__head">
            <button className="dist__back" onClick={backToDirectory} title="Back to distributors">&larr;</button>
            <h2>{account?.distributor}</h2>
            <button className="dist__infobtn" onClick={openInfo} title="Distributor details">&#9432; Info</button>
            <div className="dist__filters">
              {FILTERS.map((f) => (
                <button key={f} className={"dist__filter" + (filter === f ? " is-on" : "")} onClick={() => setFilter(filter === f ? null : f)}>{cap(f)}</button>
              ))}
            </div>
            {selected.size > 0 ? (
              <button className="btn btn--sm btn--primary dist__payopen" onClick={() => openPayFor([...selected])}>
                Pay {selected.size} selected &middot; {money(selectedTotal)}
              </button>
            ) : (
              unpaidBills.length > 0 && (
                <button className="btn btn--sm btn--primary dist__payopen" onClick={() => openPayFor(unpaidBills.map((b) => b.invoiceId))}>
                  Pay all unpaid
                </button>
              )
            )}
          </div>

          {payOpen && account && (
            <div className="dist__pay">
              <div className="dist__payrow">
                <div className="dist__paysum">Paying <b>{payTargets.length}</b> bill{payTargets.length === 1 ? "" : "s"} &middot; <b>{money(payTotal)}</b></div>
                <label className="dist__payfield">
                  <span>Paid on</span>
                  <input type="date" value={payDate} onChange={(e) => setPayDate(e.target.value)} />
                </label>
                <label className="dist__payfield">
                  <span>How paid</span>
                  <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                    {PAY_METHODS.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
                  </select>
                </label>
                <label className="dist__payfield dist__payfield--grow">
                  <span>{refLabel(payMethod)} <small className="muted">optional</small></span>
                  <input type="text" value={payRef} onChange={(e) => setPayRef(e.target.value)} placeholder={payMethod === "cheque" ? "e.g. 100245" : ""} />
                </label>
                <div className="dist__payact">
                  <button className="btn btn--sm" onClick={() => setPayOpen(false)}>Cancel</button>
                  <button className="btn btn--sm btn--primary" onClick={submitPayment}>Mark paid</button>
                </div>
              </div>
            </div>
          )}

          {reopen && account && (
            <div className="dist__pay dist__pay--warn">
              <div className="dist__payrow">
                <div className="dist__paysum">Move <b>{reopen.invoiceNo}</b> back to Unpaid</div>
                <label className="dist__payfield">
                  <span>Penalty / bounce charge <small className="muted">optional</small></span>
                  <div className="dist__payamt"><span>&#8377;</span>
                    <input type="text" inputMode="decimal" value={penalty} onChange={(e) => setPenalty(e.target.value)} placeholder="0.00" autoFocus />
                  </div>
                </label>
                <label className="dist__payfield dist__payfield--grow">
                  <span>Reason</span>
                  <input type="text" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. cheque bounced" />
                </label>
                <div className="dist__payact">
                  <button className="btn btn--sm" onClick={() => setReopen(null)}>Cancel</button>
                  <button className="btn btn--sm btn--danger" onClick={submitReopen}>Mark unpaid</button>
                </div>
              </div>
            </div>
          )}

          <section className="dist__panel">
            <div className="dist__scroll">
              <table className="tbl tbl--flush dist__bills">
                <thead>
                  <tr>
                    <th className="dist__ck">
                      {unpaidBills.length > 0 && (
                        <input type="checkbox" aria-label="Select all unpaid"
                          checked={selected.size > 0 && selected.size === unpaidBills.length}
                          onChange={(e) => setSelected(e.target.checked ? new Set(unpaidBills.map((b) => b.invoiceId)) : new Set())} />
                      )}
                    </th>
                    <th>Bill number</th>
                    <th>Bill date</th>
                    <th>Received</th>
                    <th className="ta-right">How much I owe</th>
                  </tr>
                </thead>
                <tbody>
                  {bills.map((b) => (
                    <tr key={b.invoiceId} className={selected.has(b.invoiceId) ? "is-sel" : ""} onClick={() => openBill(b.invoiceId)}>
                      <td className="dist__ck" onClick={(e) => e.stopPropagation()}>
                        {isPayable(b) && (
                          <input type="checkbox" aria-label={"Select " + b.invoiceNo}
                            checked={selected.has(b.invoiceId)} onChange={() => toggleSelect(b.invoiceId)} />
                        )}
                      </td>
                      <td>
                        <b>{b.invoiceNo}</b>
                        <small>open parsed bill &rsaquo;</small>
                      </td>
                      <td>{shortDate(b.date)}</td>
                      <td>
                        <span className={"dist__tag " + (b.status === "accepted" ? "dist__tag--recv" : "dist__tag--wait")}>{statusLabel(b.status)}</span>
                      </td>
                      <td className="ta-right">
                        <div className="dist__owecell">
                          {b.status !== "accepted" ? (
                            <span className="muted">&mdash;</span>
                          ) : b.paid ? (
                            <>
                              <div className="dist__paidmeta">
                                <span className="dist__tag dist__tag--paid">Paid</span>
                                <small className="muted">{methodLabel(b.method)}{b.reference ? " \u00b7 " + b.reference : ""}{b.paidAt ? " \u00b7 " + shortDate(b.paidAt) : ""}</small>
                              </div>
                              <button className="dist__undo" onClick={(e) => { e.stopPropagation(); openReopen(b); }}>Undo</button>
                            </>
                          ) : (
                            <>
                              <div className="dist__owecol">
                                <b>{money(b.outstanding)}</b>
                                {b.penalty > 0 && <small className="dist__pen">incl. {money(b.penalty)} bounce charge</small>}
                              </div>
                              <span className="dist__tag dist__tag--due">Unpaid</span>
                              <button className="dist__markpaid" onClick={(e) => { e.stopPropagation(); openPayFor([b.invoiceId]); }}>Mark paid</button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                  {account && bills.length === 0 && <tr><td colSpan={5} className="muted">No bills in this view.</td></tr>}
                </tbody>
              </table>
            </div>
            <footer className="dist__total">
              <span>I owe {account?.distributor}</span>
              <b>{money(account?.owed ?? 0)}</b>
            </footer>
          </section>
        </>
      )}

      {infoOpen && account && (
        <>
          <div className="dist__overlay" onClick={() => setInfoOpen(false)} />
          <div className="dist__infocard" role="dialog" aria-label="Distributor details">
            <div className="dist__infohd">
              <b>Distributor details</b>
              <button className="linklike" onClick={() => setInfoOpen(false)}>close</button>
            </div>
            <div className="dist__infobody">
              <label className="dist__infofield">
                <span>Distributor</span>
                <input value={account.distributor} disabled />
              </label>
              <div className="dist__infofield">
                <span>Phone number(s)</span>
                {info.phones.map((ph, i) => (
                  <div key={i} className="dist__phonerow">
                    <input value={ph} onChange={(e) => setInfo((s) => ({ ...s, phones: s.phones.map((p, j) => (j === i ? e.target.value : p)) }))} placeholder="e.g. 98200 12345" />
                    {info.phones.length > 1 && (
                      <button className="dist__phonex" title="Remove" onClick={() => setInfo((s) => ({ ...s, phones: s.phones.filter((_, j) => j !== i) }))}>&times;</button>
                    )}
                  </div>
                ))}
                <button className="dist__addphone" onClick={() => setInfo((s) => ({ ...s, phones: [...s.phones, ""] }))}>+ Add another number</button>
              </div>
              <label className="dist__infofield">
                <span>Email</span>
                <input value={info.email} onChange={(e) => setInfo((s) => ({ ...s, email: e.target.value }))} placeholder="bills@distributor.com" />
              </label>
              <div className="dist__inforow">
                <label className="dist__infofield">
                  <span>PAN number</span>
                  <input value={info.pan} onChange={(e) => setInfo((s) => ({ ...s, pan: e.target.value }))} placeholder="ABCDE1234F" />
                </label>
                <label className="dist__infofield">
                  <span>GST number</span>
                  <input value={info.gst} onChange={(e) => setInfo((s) => ({ ...s, gst: e.target.value }))} placeholder="27ABCDE1234F1Z5" />
                </label>
              </div>
              <label className="dist__infofield">
                <span>Drug licence (DL) number</span>
                <input value={info.dl} onChange={(e) => setInfo((s) => ({ ...s, dl: e.target.value }))} placeholder="20B-… / 21B-…" />
              </label>
            </div>
            <div className="dist__infofoot">
              <small className="muted">Kept for bill retention &mdash; matched against bills that arrive by mail or WhatsApp.</small>
              <button className="btn btn--sm btn--primary" onClick={saveInfo}>Save</button>
            </div>
          </div>
        </>
      )}

      {bill && (
        <>
          <div className="dist__overlay" onClick={() => setBill(null)} />
          <aside className="drawer drawer--wide">
            <div className="drawer__head">
              <div>
                <b>Purchase bill {bill.invoiceNo}</b>
                <div className="muted">{bill.distributor} &middot; parsed copy</div>
              </div>
              <button className="linklike" onClick={() => setBill(null)}>close</button>
            </div>
            <div className="drawer__body">
              <div className="dist__billmeta">
                <div><small>Distributor</small><b>{bill.distributor}</b></div>
                <div><small>Bill number</small><b>{bill.invoiceNo}</b></div>
                <div><small>Bill date</small><b>{shortDate(bill.date)}</b></div>
                <div><small>Status</small><b>{statusLabel(bill.status)}</b></div>
              </div>
              <table className="tbl dist__lines">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Medicine</th>
                    <th>Batch</th>
                    <th>Expiry</th>
                    <th className="ta-right">MRP</th>
                    <th className="ta-right">Rate</th>
                    <th className="ta-right">Qty</th>
                    <th className="ta-right">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {bill.lines.map((l, i) => (
                    <tr key={l.lineId}>
                      <td>{i + 1}</td>
                      <td>
                        <b>{l.medName || l.medId}</b>
                        {l.matchedBrand && l.matchedBrand !== l.medName && <small className="muted"> &rarr; {l.matchedBrand}</small>}
                      </td>
                      <td className="mono">{l.batchNo || "\u2014"}</td>
                      <td>{l.exp || "\u2014"}</td>
                      <td className="ta-right">{money(l.mrp)}</td>
                      <td className="ta-right">{money(l.rate)}</td>
                      <td className="ta-right">{l.orderedQty}</td>
                      <td className="ta-right">{money(l.rate * l.orderedQty)}</td>
                    </tr>
                  ))}
                  {bill.lines.length === 0 && <tr><td colSpan={8} className="muted">No lines on this bill.</td></tr>}
                </tbody>
              </table>
              <div className="dist__billtotal">
                <span>Goods total <span className="muted">(rate &times; qty)</span></span>
                <b>{money(bill.lines.reduce((s, l) => s + l.rate * l.orderedQty, 0))}</b>
              </div>
            </div>
          </aside>
        </>
      )}
    </div>
  );
}
