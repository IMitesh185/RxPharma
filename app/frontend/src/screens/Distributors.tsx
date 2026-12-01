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

type BillFilter = "unpaid" | "dueSoon" | "overdue" | "paid" | null;
const FILTERS: { id: Exclude<BillFilter, null>; label: string }[] = [
  { id: "unpaid", label: "Unpaid" },
  { id: "dueSoon", label: "Due in 7 days" },
  { id: "overdue", label: "Overdue" },
  { id: "paid", label: "Paid" },
];

const isPayable = (b: DistributorBillView) => b.status === "accepted" && !b.paid;

// No filter = every bill, unpaid first then paid (still-arriving bills last).
// A chip narrows to just that set; clicking it again clears back to this default.
function matchesFilter(b: DistributorBillView, filter: Exclude<BillFilter, null>): boolean {
  if (filter === "paid") return b.paid;
  if (filter === "dueSoon") return isPayable(b) && Boolean(b.dueSoon || b.overdue);
  if (filter === "overdue") return isPayable(b) && Boolean(b.overdue);
  return isPayable(b);
}
function billRank(b: DistributorBillView): number {
  if (isPayable(b)) return 0;   // unpaid
  if (b.paid) return 1;         // paid
  return 2;                     // still arriving (no outstanding yet)
}
const todayIso = () => new Date().toISOString().slice(0, 10);

type DirFilter = "all" | "dueSoon" | "pendingCn" | "owed";

// Buy & Stock · Distributors — the supplier side of the shop. The landing lists
// every distributor, what I owe them (the sum of their unpaid bills), applied and
// pending credit notes, due-soon bills, and their latest purchase bill. Open one
// to see its bills, manage credit notes/return claims, reconcile statements, and
// allocate payments.
export function Distributors() {
  const [dir, setDir] = useState<DistributorDirectoryView | null>(null);
  const [account, setAccount] = useState<DistributorAccountView | null>(null);
  const [mode, setMode] = useState<"directory" | "account">("directory");
  const [dirFilter, setDirFilter] = useState<DirFilter>("all");
  const [search, setSearch] = useState("");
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
  const [info, setInfo] = useState<{ terms: string; minOrderRs: string; phones: string[]; email: string; pan: string; gst: string; dl: string }>(
    { terms: "", minOrderRs: "", phones: [""], email: "", pan: "", gst: "", dl: "" });
  const [reconOpen, setReconOpen] = useState(false);
  const [stmtRef, setStmtRef] = useState("");
  const [stmtAmtRs, setStmtAmtRs] = useState("");
  const [reconResult, setReconResult] = useState<{ localDue: number; statementAmount: number; variance: number } | null>(null);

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
      terms: account.terms ?? "",
      minOrderRs: account.minOrder ? String((account.minOrder / 100).toFixed(0)) : "",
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
    const minOrder = info.minOrderRs.trim() ? Math.max(0, Math.round(Number(info.minOrderRs) * 100)) : 0;
    try {
      await sendCommand({
        name: "distributor.upsert",
        payload: {
          name: account.distributor,
          terms: info.terms.trim(),
          minOrder: Number.isFinite(minOrder) ? minOrder : 0,
          phones,
          email: info.email.trim(),
          pan: info.pan.trim(),
          gst: info.gst.trim(),
          dl: info.dl.trim(),
        },
        correlation: newCorrelation(),
      });
      setInfoOpen(false);
      await refreshAccount(account.distributor);
      await refreshDirectory();
      setMsg("Saved distributor details.");
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function receiveCn(cnId: string) {
    if (!account) return;
    try {
      await sendCommand({ name: "payments.receiveCreditNote", payload: { cnId }, correlation: newCorrelation() });
      setMsg("Credit note marked as received — ready to apply to balance.");
      await refreshAccount(account.distributor);
      await refreshDirectory();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function applyCn(cnId: string) {
    if (!account) return;
    try {
      await sendCommand({ name: "payments.applyCreditNote", payload: { cnId }, correlation: newCorrelation() });
      setMsg("Credit note applied — net payable balance reduced.");
      await refreshAccount(account.distributor);
      await refreshDirectory();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function submitReconcile() {
    if (!account) return;
    const amt = Math.round(Number(stmtAmtRs) * 100);
    if (!Number.isFinite(amt) || amt < 0) {
      setMsg("Enter a valid statement amount.");
      return;
    }
    try {
      const r = await sendCommand({
        name: "payments.reconcileStatement",
        payload: { distributor: account.distributor, statementRef: stmtRef.trim() || "Statement", statementAmount: amt },
        correlation: newCorrelation(),
      });
      setReconResult({
        localDue: Number(r.result.localDue ?? 0),
        statementAmount: amt,
        variance: Number(r.result.variance ?? 0),
      });
      setMsg("Statement compared with our records.");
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

  const dirRows = (dir?.rows ?? []).filter((r) => {
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      if (!r.name.toLowerCase().includes(q) && !(r.lastBillNo || "").toLowerCase().includes(q)) return false;
    }
    if (dirFilter === "dueSoon") return (r.dueSoonCount ?? 0) > 0 || (r.overdueCount ?? 0) > 0;
    if (dirFilter === "pendingCn") return (r.pendingCns ?? 0) > 0;
    if (dirFilter === "owed") return r.owed > 0;
    return true;
  });

  return (
    <div className="dist">
      {mode === "directory" ? (
        <>
          <div className="dist__head" style={{ flexWrap: "wrap", gap: "8px" }}>
            <h1 className="page-head__title">Distributors &amp; Supplier Accounts</h1>
            <span className="muted">{dir ? `${dir.rows.length} supplier${dir.rows.length === 1 ? "" : "s"}` : "loading\u2026"}</span>
            <input
              placeholder="Find distributor or bill number…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ maxWidth: "240px", padding: "4px 8px" }}
            />
            <div className="dist__filters">
              <button className={"dist__filter" + (dirFilter === "all" ? " is-on" : "")} onClick={() => setDirFilter("all")}>All</button>
              <button className={"dist__filter" + (dirFilter === "dueSoon" ? " is-on" : "")} onClick={() => setDirFilter(dirFilter === "dueSoon" ? "all" : "dueSoon")}>
                Due in 7 days / Overdue {(dir?.dueSoonBillCount || dir?.overdueBillCount) ? `(${(dir?.dueSoonBillCount ?? 0) + (dir?.overdueBillCount ?? 0)})` : ""}
              </button>
              <button className={"dist__filter" + (dirFilter === "pendingCn" ? " is-on" : "")} onClick={() => setDirFilter(dirFilter === "pendingCn" ? "all" : "pendingCn")}>
                Awaiting credit {dir?.totalPendingCns ? `(${money(dir.totalPendingCns)})` : ""}
              </button>
              <button className={"dist__filter" + (dirFilter === "owed" ? " is-on" : "")} onClick={() => setDirFilter(dirFilter === "owed" ? "all" : "owed")}>
                Unpaid only
              </button>
            </div>
            <span className="status">{msg}</span>
          </div>
          <section className="dist__panel">
            <div className="dist__scroll">
              <table className="tbl tbl--flush dist__table">
                <thead>
                  <tr>
                    <th>Distributor &amp; Terms</th>
                    <th>Last purchase bill</th>
                    <th>Due status &amp; Claims</th>
                    <th className="ta-right">Unpaid bills</th>
                    <th className="ta-right">Net payable</th>
                  </tr>
                </thead>
                <tbody>
                  {dirRows.map((r) => (
                    <tr key={r.name} className="dist__row" onClick={() => openAccount(r.name)}>
                      <td>
                        <b>{r.name}</b>
                        {r.billCount > 0 && <small className="muted"> {r.billCount} bill{r.billCount === 1 ? "" : "s"}</small>}
                        {r.terms ? <div><small className="muted">Terms: {r.terms}{r.minOrder ? ` · Min order ${money(r.minOrder)}` : ""}</small></div> : null}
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
                      <td>
                        {(r.overdueCount ?? 0) > 0 && <span className="pill pill--expired">{r.overdueCount} overdue</span>}{" "}
                        {(r.dueSoonCount ?? 0) > 0 && <span className="pill pill--short_dated">{r.dueSoonCount} due in ≤7d</span>}{" "}
                        {(r.pendingCns ?? 0) > 0 && <small className="muted">Claims awaiting credit: {money(r.pendingCns ?? 0)}</small>}
                        {!(r.overdueCount || r.dueSoonCount || r.pendingCns) && <span className="muted">&mdash;</span>}
                      </td>
                      <td className="ta-right dist__owe">
                        {r.owed > 0 ? money(r.owed) : <span className="muted">clear</span>}
                        {(r.appliedCn ?? 0) > 0 && <div><small className="ok">&minus;{money(r.appliedCn ?? 0)} CN applied</small></div>}
                      </td>
                      <td className="ta-right dist__owe">
                        <b>{(r.netOwed ?? r.owed) > 0 ? money(r.netOwed ?? r.owed) : <span className="muted">clear</span>}</b>
                      </td>
                    </tr>
                  ))}
                  {dir && dirRows.length === 0 && <tr><td colSpan={5} className="muted">No distributors match this filter.</td></tr>}
                </tbody>
              </table>
            </div>
            <footer className="dist__total" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "12px" }}>
              <span>Unpaid bills total: <b>{money(dir?.totalOwed ?? 0)}</b></span>
              {(dir?.totalPendingCns ?? 0) > 0 && (
                <span className="muted">Return/shortage claims awaiting credit (not deducted yet): <b>{money(dir?.totalPendingCns ?? 0)}</b></span>
              )}
              <span>Net payable (after applied credits): <b>{money(dir?.totalNetOwed ?? dir?.totalOwed ?? 0)}</b></span>
            </footer>
          </section>
        </>
      ) : (
        <>
          <div className="dist__head" style={{ flexWrap: "wrap", gap: "8px" }}>
            <button className="dist__back" onClick={backToDirectory} title="Back to distributors">&larr;</button>
            <h2>{account?.distributor}</h2>
            {account?.terms && <span className="pill">{account.terms}</span>}
            {account?.minOrder ? <span className="muted">Min order {money(account.minOrder)}</span> : null}
            <button className="dist__infobtn" onClick={openInfo} title="Distributor details">&#9432; Info &amp; Terms</button>
            <button className="btn btn--sm btn--ghost" onClick={() => { setReconOpen((v) => !v); setReconResult(null); }}>
              Reconcile statement
            </button>
            <div className="dist__filters">
              {FILTERS.map((f) => (
                <button key={f.id} className={"dist__filter" + (filter === f.id ? " is-on" : "")} onClick={() => setFilter(filter === f.id ? null : f.id)}>{f.label}</button>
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

          {reconOpen && account && (
            <div className="dist__pay" style={{ marginBottom: "8px" }}>
              <div className="dist__payrow" style={{ flexWrap: "wrap", gap: "8px" }}>
                <div className="dist__paysum"><b>Reconcile supplier statement</b> &middot; Our net payable: <b>{money(account.netOwed ?? account.owed)}</b></div>
                <label className="dist__payfield">
                  <span>Statement ref</span>
                  <input type="text" value={stmtRef} onChange={(e) => setStmtRef(e.target.value)} placeholder="e.g. STMT-OCT" />
                </label>
                <label className="dist__payfield">
                  <span>Statement balance (&#8377;)</span>
                  <input type="number" step="0.01" value={stmtAmtRs} onChange={(e) => setStmtAmtRs(e.target.value)} placeholder="0.00" />
                </label>
                <div className="dist__payact">
                  <button className="btn btn--sm" onClick={() => setReconOpen(false)}>Close</button>
                  <button className="btn btn--sm btn--primary" onClick={submitReconcile}>Compare</button>
                </div>
              </div>
              {reconResult && (
                <div style={{ marginTop: "8px", fontSize: "0.9rem" }}>
                  Our net payable: <b>{money(reconResult.localDue)}</b> &middot; Supplier statement: <b>{money(reconResult.statementAmount)}</b> &middot;{" "}
                  {reconResult.variance === 0 ? (
                    <span className="ok"><b>Matches exactly (₹0.00 difference)</b></span>
                  ) : (
                    <span className="bad">
                      <b>Difference: {reconResult.variance > 0 ? "Supplier asks " + money(reconResult.variance) + " more" : "Our record is " + money(-reconResult.variance) + " higher"}</b>
                    </span>
                  )}
                </div>
              )}
            </div>
          )}

          {(account?.creditNotes?.length ?? 0) > 0 && (
            <div className="dist__pay" style={{ marginBottom: "8px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "6px" }}>
                <b>Return claims &amp; shortage credit notes ({account!.creditNotes!.length})</b>
                <small className="muted">Pending claims do not reduce your payable balance until the credit note is received and applied.</small>
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                {account!.creditNotes!.map((cn) => (
                  <div key={cn.cnId} style={{ padding: "6px 10px", border: "1px solid var(--border, #ddd)", borderRadius: "6px", display: "flex", alignItems: "center", gap: "8px", background: "#fff" }}>
                    <span className="mono">{cn.cnId.slice(0, 10)}</span>
                    <b>{money(cn.amount)}</b>
                    <span className={"pill pill--" + cn.status}>
                      {cn.status === "expected" ? "Awaiting credit note" : cn.status === "received" ? "Credit note received" : "Applied to balance"}
                    </span>
                    {cn.status === "expected" && (
                      <button className="btn btn--sm" onClick={() => receiveCn(cn.cnId)}>Mark CN received</button>
                    )}
                    {cn.status === "received" && (
                      <button className="btn btn--sm btn--primary" onClick={() => applyCn(cn.cnId)}>Apply to balance</button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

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
                    <th>Bill date &amp; Due</th>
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
                      <td>
                        <div>{shortDate(b.date)}</div>
                        {b.dueDate && !b.paid && (
                          <small className={b.overdue ? "bad" : b.dueSoon ? "warn" : "muted"}>
                            Due {shortDate(b.dueDate)}
                            {b.daysUntilDue != null
                              ? b.daysUntilDue < 0
                                ? ` (overdue ${-b.daysUntilDue}d)`
                                : b.daysUntilDue === 0
                                  ? " (due today)"
                                  : ` (in ${b.daysUntilDue}d)`
                              : ""}
                          </small>
                        )}
                      </td>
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
            <footer className="dist__total" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "12px" }}>
              <span>Unpaid bills ({account?.distributor}): <b>{money(account?.owed ?? 0)}</b></span>
              {(account?.appliedCn ?? 0) > 0 && <span className="ok">Applied credit notes: <b>&minus;{money(account?.appliedCn ?? 0)}</b></span>}
              {(account?.pendingCns ?? 0) > 0 && <span className="muted">Claims awaiting credit: <b>{money(account?.pendingCns ?? 0)}</b></span>}
              <span>Net payable: <b>{money(account?.netOwed ?? account?.owed ?? 0)}</b></span>
            </footer>
          </section>
        </>
      )}

      {infoOpen && account && (
        <>
          <div className="dist__overlay" onClick={() => setInfoOpen(false)} />
          <div className="dist__infocard" role="dialog" aria-label="Distributor details">
            <div className="dist__infohd">
              <b>Distributor details &amp; terms</b>
              <button className="linklike" onClick={() => setInfoOpen(false)}>close</button>
            </div>
            <div className="dist__infobody">
              <label className="dist__infofield">
                <span>Distributor</span>
                <input value={account.distributor} disabled />
              </label>
              <div className="dist__inforow">
                <label className="dist__infofield">
                  <span>Credit terms &amp; return policy</span>
                  <input value={info.terms} onChange={(e) => setInfo((s) => ({ ...s, terms: e.target.value }))} placeholder="e.g. net 30 days, return 70%" />
                </label>
                <label className="dist__infofield">
                  <span>Minimum order value (&#8377;)</span>
                  <input type="number" min={0} value={info.minOrderRs} onChange={(e) => setInfo((s) => ({ ...s, minOrderRs: e.target.value }))} placeholder="e.g. 500" />
                </label>
              </div>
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
