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
  const [data, setData] = useState<unknown>(null);
  const [msg, setMsg] = useState("");

  const load = useCallback(async (id: TabId) => {
    const spec = TABS.find((t) => t.id === id)!;
    try {
      const r = await runQuery({ name: spec.q, params: {} });
      setData(r.data);
      setMsg("");
    } catch (e) {
      setData(null);
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    load(tab);
  }, [tab, load]);

  return (
    <div className="rep">
      <div className="rep__bar">
        <div className="rep__tabs">
          {TABS.map((t) => (
            <button key={t.id} className={"rep__tab" + (t.id === tab ? " is-active" : "")} onClick={() => setTab(t.id)}>
              {t.label}
            </button>
          ))}
        </div>
        <button className="btn btn--sm" onClick={() => window.print()}>Print / PDF</button>
      </div>

      <section className="pane rep__pane">
        {data === null ? <span className="muted">{msg || "Loading…"}</span> : <Body tab={tab} data={data} />}
      </section>
    </div>
  );
}

function Body({ tab, data }: { tab: TabId; data: unknown }) {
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
    return (
      <>
        <h3>GST · taxable turnover</h3>
        <div className="rep__kpis">
          <Kpi label="turnover" value={money(d.turnover)} tone="strong" />
          <Kpi label="bills" value={String(d.saleCount)} />
          <Kpi label="days" value={String(d.rows.length)} />
        </div>
        <table className="tbl">
          <thead><tr><th>date</th><th className="ta-right">turnover</th></tr></thead>
          <tbody>
            {d.rows.map((r) => (
              <tr key={r.date}><td>{r.date}</td><td className="ta-right">{money(r.turnover)}</td></tr>
            ))}
            {d.rows.length === 0 && <tr><td colSpan={2} className="muted">No turnover in range.</td></tr>}
          </tbody>
        </table>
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
