import { useCallback, useEffect, useState } from "react";
import { runQuery, type Rejection } from "../ipc";
import type {
  AdherenceReport, DayBookReport, ExpiryReport, GstReport,
  PayablesReport, ReceivablesReport, RegisterReport, SchemeMarginReport,
} from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const TABS = [
  { id: "dayBook", label: "Day-book", q: "report.dayBook" },
  { id: "receivables", label: "Receivables", q: "report.receivables" },
  { id: "payables", label: "Payables", q: "report.payables" },
  { id: "expiry", label: "Expiry", q: "report.expiry" },
  { id: "gst", label: "GST turnover", q: "report.gst" },
  { id: "register", label: "Register", q: "report.register" },
  { id: "schemeMargin", label: "Schemes", q: "report.schemeMargin" },
  { id: "adherence", label: "Adherence", q: "report.adherence" },
] as const;

type TabId = (typeof TABS)[number]["id"];

function Kpi({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className={"rep__kpi" + (tone ? " rep__kpi--" + tone : "")}>
      <span className="rep__kpival">{value}</span>
      <span className="rep__kpilabel">{label}</span>
    </div>
  );
}

// W11 · Reports — standing back. Every figure here is a reconstruction of the
// retained event log, and each headline KPI reconciles exactly with the detail
// it summarises (O-18). Producible offline; print for an A4/PDF statutory copy.
export function Reports() {
  const [tab, setTab] = useState<TabId>("dayBook");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [data, setData] = useState<unknown>(null);
  const [loadedTab, setLoadedTab] = useState<TabId | null>(null);
  const [msg, setMsg] = useState("");

  const load = useCallback(async (id: TabId, f = "", t = "") => {
    const spec = TABS.find((x) => x.id === id)!;
    const params: Record<string, unknown> = {};
    if (id === "gst") {
      if (f) params.from = f;
      if (t) params.to = t;
    }
    try {
      const r = await runQuery({ name: spec.q, params });
      setData(r.data);
      setLoadedTab(id);
      setMsg("");
    } catch (e) {
      setData(null);
      setLoadedTab(null);
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    load(tab, from, to);
  }, [tab, from, to, load]);

  return (
    <div className="rep">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Reports</h1>
          <p className="page-head__sub">Day-book, receivables, payables, expiry, GST turnover, and registers.</p>
        </div>
        <div className="page-head__acts">
          <button className="btn" onClick={() => window.print()}>Print / PDF</button>
        </div>
      </header>
      <div className="rep__bar">
        <div className="rep__tabs">
          {TABS.map((t) => (
            <button key={t.id} className={"rep__tab" + (t.id === tab ? " is-active" : "")} onClick={() => setTab(t.id)}>
              {t.label}
            </button>
          ))}
        </div>
      </div>

      <section className="pane rep__pane">
        {data === null || loadedTab !== tab ? (
          <span className="muted">{msg || "Loading…"}</span>
        ) : (
          <Body tab={tab} data={data} from={from} to={to} onDateChange={(f, t) => { setFrom(f); setTo(t); }} />
        )}
      </section>
    </div>
  );
}

function downloadCaCsv(d: GstReport) {
  const lines: string[] = [
    "# RxPharma CA & Tax Records Export (Read-only extract — preparing this export does NOT file a tax return)",
    `# Period,${d.from || "All"},to,${d.to || "All"}`,
    `# Sales Turnover (Rs),${(d.turnover / 100).toFixed(2)},Sales Bills,${d.saleCount}`,
    `# Accepted Purchase Value (Rs),${((d.purchaseTotal ?? 0) / 100).toFixed(2)},Purchase Bills,${d.purchaseCount ?? 0}`,
    "",
    "SECTION,DOC_NO,DATE,PARTY,GSTIN,STATUS_OR_METHOD,TAXABLE_OR_GROSS_RS,RECORDED_GST_RS,TOTAL_OR_CREDIT_RS,NOTES",
  ];
  for (const s of d.salesInvoices ?? []) {
    lines.push(`SALES_INVOICE,"${s.billNo}",${s.date},"${s.customerName}",,${s.method},${(s.gross / 100).toFixed(2)},,${(s.total / 100).toFixed(2)},"discount ${(s.discountTotal / 100).toFixed(2)}"`);
  }
  for (const p of d.purchaseInvoices ?? []) {
    const gstStr = p.recordedGstTotal != null ? (p.recordedGstTotal / 100).toFixed(2) : "NOT_RECORDED";
    lines.push(`PURCHASE_INVOICE,"${p.invoiceNo}",${p.date},"${p.distributor}","${p.supplierGstin}",${p.status},${(p.taxableTotal / 100).toFixed(2)},${gstStr},${(p.amount / 100).toFixed(2)},"missing_gst_lines:${p.missingGstLines}"`);
  }
  for (const a of d.amendments ?? []) {
    lines.push(`BILL_AMENDMENT,"${a.invoiceNo}",${a.date},"${a.distributor}",,${a.noteRaised ? "note_raised" : "note_pending"},${(a.taxableChange / 100).toFixed(2)},,${(a.amountChange / 100).toFixed(2)},"${a.medName}: ${a.reason}"`);
  }
  for (const r of d.returnsAndCredits ?? []) {
    lines.push(`PURCHASE_RETURN,"${r.invoiceNo}",,"${r.distributor}",,${r.status} (${r.creditNoteStatus || "none"}),${(r.acquisitionValue / 100).toFixed(2)},,${(r.credit / 100).toFixed(2)},"${r.brand} batch ${r.batchNo} qty ${r.qty}"`);
  }
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `rxpharma-ca-export-${d.from || "all"}-to-${d.to || "all"}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

function Body({
  tab,
  data,
  from = "",
  to = "",
  onDateChange,
}: {
  tab: TabId;
  data: unknown;
  from?: string;
  to?: string;
  onDateChange?: (f: string, t: string) => void;
}) {
  if (tab === "dayBook") {
    const d = data as DayBookReport;
    return (
      <>
        <h3>Day-book · {d.date}</h3>
        <div className="rep__kpis">
          <Kpi label="takings" value={money(d.total)} tone="strong" />
          <Kpi label="bills" value={String(d.count)} />
          <Kpi label="paid" value={money(d.byMethod.paid ?? 0)} />
          <Kpi label="udhar" value={money(d.byMethod.udhar ?? 0)} />
        </div>
        <table className="tbl">
          <thead><tr><th>bill</th><th>customer</th><th>method</th><th>scheduled</th><th className="ta-right">total</th></tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={r.saleId}>
                <td className="mono">{r.saleId.slice(0, 10)}…</td>
                <td>{r.customerId ?? "—"}</td>
                <td><span className={"pill pill--" + r.method}>{r.method}</span></td>
                <td>{r.scheduled ? "yes" : "—"}</td>
                <td className="ta-right">{money(r.total)}</td>
              </tr>
            ))}
            {d.rows.length === 0 && <tr><td colSpan={5} className="muted">No sales for this day.</td></tr>}
          </tbody>
        </table>
      </>
    );
  }
  if (tab === "receivables") {
    const d = data as ReceivablesReport;
    return (
      <>
        <h3>Receivables (udhar)</h3>
        <div className="rep__kpis">
          <Kpi label="outstanding" value={money(d.total)} tone="strong" />
          <Kpi label="0–30" value={money(d.bucket0_30)} />
          <Kpi label="31–60" value={money(d.bucket31_60)} />
          <Kpi label="60+" value={money(d.bucket60plus)} tone="bad" />
          <Kpi label="accounts" value={String(d.count)} />
        </div>
        <table className="tbl">
          <thead><tr><th>customer</th><th className="ta-right">0–30</th><th className="ta-right">31–60</th><th className="ta-right">60+</th><th className="ta-right">balance</th></tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={r.customerId}>
                <td>{r.name ?? r.customerId}</td>
                <td className="ta-right">{money(r.bucket0_30)}</td>
                <td className="ta-right">{money(r.bucket31_60)}</td>
                <td className="ta-right">{money(r.bucket60plus)}</td>
                <td className="ta-right"><b>{money(r.balance)}</b></td>
              </tr>
            ))}
            {d.rows.length === 0 && <tr><td colSpan={5} className="muted">No open receivables.</td></tr>}
          </tbody>
        </table>
      </>
    );
  }
  if (tab === "payables") {
    const d = data as PayablesReport;
    return (
      <>
        <h3>Payables (distributors)</h3>
        <div className="rep__kpis">
          <Kpi label="due" value={money(d.totalDue)} tone="strong" />
          <Kpi label="true-net" value={money(d.totalTrueNet)} />
          <Kpi label="gross" value={money(d.totalGross)} />
          <Kpi label="distributors" value={String(d.count)} />
        </div>
        <table className="tbl">
          <thead><tr><th>distributor</th><th className="ta-right">gross</th><th className="ta-right">CN</th><th className="ta-right">true-net</th><th className="ta-right">due</th></tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={r.name}>
                <td>{r.name}</td>
                <td className="ta-right">{money(r.gross)}</td>
                <td className="ta-right">{money(r.appliedCn)}</td>
                <td className="ta-right">{money(r.trueNet)}</td>
                <td className="ta-right"><b>{money(r.due)}</b></td>
              </tr>
            ))}
            {d.rows.length === 0 && <tr><td colSpan={5} className="muted">No payables.</td></tr>}
          </tbody>
        </table>
      </>
    );
  }
  if (tab === "expiry") {
    const d = data as ExpiryReport;
    return (
      <>
        <h3>Expiry · units at risk</h3>
        <div className="rep__kpis">
          <Kpi label="units at risk" value={String(d.unitsAtRisk)} tone="strong" />
          {Object.entries(d.byStatus ?? {}).map(([s, n]) => <Kpi key={s} label={s.replace("_", "-")} value={String(n)} />)}
        </div>
        <table className="tbl">
          <thead><tr><th>batch</th><th>product</th><th>expires</th><th>status</th><th className="ta-right">qty</th></tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={r.batchId}>
                <td className="mono">{r.batchNo}</td>
                <td>{r.productId}</td>
                <td>{r.exp}</td>
                <td><span className={"pill pill--" + r.status}>{r.status.replace("_", "-")}</span></td>
                <td className="ta-right">{r.qty}</td>
              </tr>
            ))}
            {d.rows.length === 0 && <tr><td colSpan={5} className="muted">Nothing at risk.</td></tr>}
          </tbody>
        </table>
      </>
    );
  }
  if (tab === "gst") {
    const d = data as GstReport;
    const exceptions = d.exceptions ?? [];
    const salesInvoices = d.salesInvoices ?? [];
    const purchaseInvoices = d.purchaseInvoices ?? [];
    const amendments = d.amendments ?? [];
    const returnsAndCredits = d.returnsAndCredits ?? [];
    return (
      <>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "8px" }}>
          <div>
            <h3>GST, Tax Records &amp; CA Export</h3>
            <small className="muted">
              Read-only transaction records for your CA. Tax rates are never assumed when not recorded on a bill. Exporting does not file a tax return.
            </small>
          </div>
          <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "4px", fontSize: "0.84rem" }}>
              From
              <input type="date" value={from} onChange={(e) => onDateChange?.(e.target.value, to)} />
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: "4px", fontSize: "0.84rem" }}>
              To
              <input type="date" value={to} onChange={(e) => onDateChange?.(from, e.target.value)} />
            </label>
            {(from || to) && (
              <button className="btn btn--sm btn--ghost" onClick={() => onDateChange?.("", "")}>All dates</button>
            )}
            <button className="btn btn--sm btn--primary" onClick={() => downloadCaCsv(d)}>
              Download CSV for CA
            </button>
          </div>
        </div>

        <div className="rep__kpis">
          <Kpi label="sales turnover" value={money(d.turnover)} tone="strong" />
          <Kpi label="sales bills" value={String(d.saleCount)} />
          <Kpi label="accepted purchases" value={money(d.purchaseTotal ?? 0)} />
          <Kpi label="purchase bills" value={String(d.purchaseCount ?? 0)} />
          <Kpi label="return credits" value={money(d.returnCreditTotal ?? 0)} />
          <Kpi label="items to check" value={String(exceptions.length)} tone={exceptions.length > 0 ? "bad" : undefined} />
        </div>

        {exceptions.length > 0 && (
          <div style={{ margin: "10px 0", padding: "10px 12px", background: "var(--surface-2, #fdf8ec)", border: "1px solid var(--border, #e6d5a8)", borderRadius: "6px" }}>
            <b>Incomplete or inconsistent records needing attention before CA export ({exceptions.length})</b>
            <div style={{ display: "flex", flexDirection: "column", gap: "6px", marginTop: "6px" }}>
              {exceptions.map((ex) => (
                <div key={ex.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                  <span>
                    <span className={ex.severity === "error" ? "bad" : "warn"}>● </span>
                    {ex.message}
                  </span>
                  <button className="btn btn--sm" onClick={() => { location.hash = "#/" + ex.route; }}>
                    Open &rarr;
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        <h4>Daily sales turnover summary</h4>
        <table className="tbl">
          <thead><tr><th>date</th><th className="ta-right">turnover</th></tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={r.date}><td>{r.date}</td><td className="ta-right">{money(r.turnover)}</td></tr>
            ))}
            {d.rows.length === 0 && <tr><td colSpan={2} className="muted">No turnover in range.</td></tr>}
          </tbody>
        </table>

        {salesInvoices.length > 0 && (
          <>
            <h4 style={{ marginTop: "14px" }}>Sales invoices ({salesInvoices.length})</h4>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Bill no</th>
                  <th>Date</th>
                  <th>Customer</th>
                  <th>Method</th>
                  <th className="ta-right">Gross</th>
                  <th className="ta-right">Discount</th>
                  <th className="ta-right">Net total</th>
                </tr>
              </thead>
              <tbody>
                {salesInvoices.map((s) => (
                  <tr key={s.saleId} style={{ cursor: "pointer" }} onClick={() => { location.hash = "#/bills"; }}>
                    <td className="mono">{s.billNo}</td>
                    <td>{s.date}</td>
                    <td>{s.customerName}</td>
                    <td><span className={"pill pill--" + s.method}>{s.method}</span></td>
                    <td className="ta-right">{money(s.gross)}</td>
                    <td className="ta-right">{s.discountTotal ? money(s.discountTotal) : "—"}</td>
                    <td className="ta-right"><b>{money(s.total)}</b></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}

        {purchaseInvoices.length > 0 && (
          <>
            <h4 style={{ marginTop: "14px" }}>Purchase invoices &amp; supplier GST details ({purchaseInvoices.length})</h4>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Invoice no</th>
                  <th>Date</th>
                  <th>Distributor</th>
                  <th>Supplier GSTIN</th>
                  <th>Status</th>
                  <th className="ta-right">Taxable</th>
                  <th className="ta-right">Recorded GST</th>
                  <th className="ta-right">Bill value</th>
                </tr>
              </thead>
              <tbody>
                {purchaseInvoices.map((p) => (
                  <tr key={p.invoiceId} style={{ cursor: "pointer" }} onClick={() => { location.hash = p.status === "accepted" ? "#/distributors" : "#/receiving"; }}>
                    <td className="mono">{p.invoiceNo}</td>
                    <td>{p.date}</td>
                    <td><b>{p.distributor}</b></td>
                    <td className="mono">{p.supplierGstin || <span className="bad">Not recorded</span>}</td>
                    <td><span className={"pill pill--" + p.status}>{p.status}</span></td>
                    <td className="ta-right">{money(p.taxableTotal)}</td>
                    <td className="ta-right">{p.recordedGstTotal != null ? money(p.recordedGstTotal) : <span className="muted">Not recorded</span>}</td>
                    <td className="ta-right"><b>{money(p.amount)}</b></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}

        {(amendments.length > 0 || returnsAndCredits.length > 0) && (
          <>
            <h4 style={{ marginTop: "14px" }}>Purchase returns &amp; credit/debit adjustments</h4>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Distributor</th>
                  <th>Ref / Bill</th>
                  <th>Item &amp; Details</th>
                  <th>Status</th>
                  <th className="ta-right">Amount / Credit</th>
                </tr>
              </thead>
              <tbody>
                {amendments.map((a) => (
                  <tr key={a.amendmentId}>
                    <td>Bill amendment</td>
                    <td>{a.distributor}</td>
                    <td className="mono">{a.invoiceNo}</td>
                    <td>{a.medName} · {a.reason}</td>
                    <td>{a.noteRaised ? <span className="ok">Note raised</span> : <span className="bad">Note pending</span>}</td>
                    <td className="ta-right">{a.amountChange > 0 ? "+" : ""}{money(a.amountChange)}</td>
                  </tr>
                ))}
                {returnsAndCredits.map((r) => (
                  <tr key={r.returnId}>
                    <td>Expiry return</td>
                    <td>{r.distributor}</td>
                    <td className="mono">{r.invoiceNo || "—"}</td>
                    <td>{r.brand} · {r.batchNo} ({r.qty} units)</td>
                    <td>{r.status}{r.creditNoteStatus ? ` · CN ${r.creditNoteStatus}` : ""}</td>
                    <td className="ta-right">{r.credit > 0 ? money(r.credit) : money(r.acquisitionValue)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </>
    );
  }
  if (tab === "register") {
    const d = data as RegisterReport;
    return (
      <>
        <h3>Scheduled-drugs register</h3>
        <div className="rep__kpis">
          <Kpi label="entries" value={String(d.count)} tone="strong" />
          <Kpi label="open" value={String(d.open)} />
        </div>
        <table className="tbl">
          <thead><tr><th>date</th><th>drug</th><th className="ta-right">qty</th><th>patient</th><th>prescriber</th><th>closed</th></tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={r.entryId}>
                <td>{r.date.slice(0, 10)}</td>
                <td>{r.drug}</td>
                <td className="ta-right">{r.qty}</td>
                <td>{r.patient ?? "—"}</td>
                <td>{r.prescriber ?? "—"}</td>
                <td>{r.closed ? "✓" : "—"}</td>
              </tr>
            ))}
            {d.rows.length === 0 && <tr><td colSpan={6} className="muted">No register entries.</td></tr>}
          </tbody>
        </table>
      </>
    );
  }
  if (tab === "schemeMargin") {
    const d = data as SchemeMarginReport;
    return (
      <>
        <h3>Scheme economics</h3>
        <div className="rep__kpis">
          <Kpi label="live schemes" value={String(d.count)} tone="strong" />
          <Kpi label="accepted" value={String(d.acceptedCount)} />
        </div>
        <table className="tbl">
          <thead><tr><th>product</th><th>offer</th><th className="ta-right">effective</th><th>expiry risk</th><th>recommend</th></tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={r.schemeId}>
                <td>{r.medId}</td>
                <td className="muted">buy {r.buyQty} + {r.freeQty}</td>
                <td className="ta-right">{money(r.effectiveCost)}</td>
                <td><span className={r.expiryRisk === "high" ? "bad" : "ok"}>{r.expiryRisk}</span></td>
                <td><b>{r.recommendation}</b></td>
              </tr>
            ))}
            {d.rows.length === 0 && <tr><td colSpan={5} className="muted">No live schemes.</td></tr>}
          </tbody>
        </table>
      </>
    );
  }
  const d = data as AdherenceReport;
  return (
    <>
      <h3>Refill adherence</h3>
      <div className="rep__kpis"><Kpi label="patients seen" value={String(d.patients)} tone="strong" /></div>
      <table className="tbl">
        <thead><tr><th>customer</th><th className="ta-right">purchases</th><th>last visit</th></tr></thead>
        <tbody>
          {d.rows.map((r) => (
            <tr key={r.customerId}><td>{r.customerId}</td><td className="ta-right">{r.purchases}</td><td>{r.lastPurchase}</td></tr>
          ))}
          {d.rows.length === 0 && <tr><td colSpan={3} className="muted">No visits recorded.</td></tr>}
        </tbody>
      </table>
    </>
  );
}
