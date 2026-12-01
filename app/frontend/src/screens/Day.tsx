import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { ColdStateView, DayActionSummaryView, ExpiringBatchView, ReadinessStatusView } from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

// W1/W10 · The day — honest start and end. Opening is gated on cold-chain
// integrity (O-2); the float starts blank and variance is a real count (O-10);
// a dated readiness receipt is filed at open and close. All rules are backend.
export function Day() {
  const [date, setDate] = useState<string>("");
  const [status, setStatus] = useState<ReadinessStatusView | null>(null);
  const [cold, setCold] = useState<ColdStateView | null>(null);
  const [expiring, setExpiring] = useState<ExpiringBatchView[]>([]);
  const [summary, setSummary] = useState<DayActionSummaryView | null>(null);
  const [floatRs, setFloatRs] = useState(2000);
  const [countRs, setCountRs] = useState(2000);
  const [tempC, setTempC] = useState(5);
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async (d?: string) => {
    try {
      const params = d ? { date: d } : {};
      const [st, cs, ex] = await Promise.all([
        runQuery<ReadinessStatusView>({ name: "readiness.status", params }),
        runQuery<ColdStateView>({ name: "inventory.getColdState", params: {} }),
        runQuery<ExpiringBatchView[]>({ name: "inventory.getExpiring", params: {} }),
      ]);
      setStatus(st.data);
      setCold(cs.data);
      setExpiring(ex.data);
      if (st.data.date) setDate(st.data.date);
      runQuery<DayActionSummaryView>({ name: "readiness.getActionSummary", params })
        .then((sum) => setSummary(sum.data))
        .catch(() => {});
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function run(name: string, payload: Record<string, unknown>, ok: string) {
    try {
      const r = await sendCommand({ name, payload, correlation: newCorrelation() });
      setMsg(ok);
      const d = (r.result.date as string) || date;
      await refresh(d);
      return r;
    } catch (e) {
      setMsg("rejected: " + describe(e));
      return null;
    }
  }

  const dayState = status?.dayState ?? "none";
  const recon = status?.reconciliation ?? null;
  const excursion = cold?.state === "excursion";
  const urgentExpiring = expiring.filter((b) => b.qty > 0 && (b.status === "expired" || b.status === "short_dated"));
  const expiredCount = urgentExpiring.filter((b) => b.status === "expired").length;
  const shortDatedCount = urgentExpiring.filter((b) => b.status === "short_dated").length;

  return (
    <div className="day">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Open / Close</h1>
          <p className="page-head__sub">Check fridge temperature, count the cash drawer, and review today&rsquo;s action items.</p>
        </div>
      </header>
      <div className="day__grid">
        <section className="pane">
          <h3>Cold chain</h3>
          <div className={"cold " + (excursion ? "cold--bad" : cold?.hasRecord ? "cold--ok" : "cold--silent")}>
            <div className="cold__state">
              {excursion ? "Temperature excursion — hold or dispose affected stock before opening" : cold?.hasRecord ? "Intact" : "No overnight cold record"}
            </div>
            <div className="muted">
              {cold?.lastReading
                ? `Last check: ${cold.lastReading.tempC === null ? "Confirmed intact" : cold.lastReading.tempC + "\u00b0C"} \u00b7 ${cold.lastReading.takenAt.slice(0, 19).replace("T", " ")}`
                : "No reading recorded yet today."}
            </div>
          </div>
          <div className="day__row">
            <label className="qty">Temp (°C)<input type="number" value={tempC} onChange={(e) => setTempC(Number(e.target.value))} /></label>
            <button className="btn" onClick={() => run("coldchain.recordReading", { tempC }, "reading recorded")}>Record reading</button>
            <button className="btn" onClick={() => run("coldchain.confirmIntact", {}, "attested intact")}>Confirm intact</button>
          </div>
          {excursion && (
            <div className="day__row">
              <span className="muted">Resolve the excursion to open the shop:</span>
              <button className="btn" onClick={() => run("coldchain.disposition", { disposition: "held", note: "held for judgement" }, "held")}>Hold</button>
              <button className="btn btn--primary" onClick={() => run("coldchain.disposition", { disposition: "disposed", note: "discarded" }, "disposed")}>Dispose</button>
            </div>
          )}

          <h3 className="day__h">Near-expiry &amp; expired stock</h3>
          <div className="day__summarybar">
            <span>
              {urgentExpiring.length === 0
                ? "No expired or short-dated batches needing action."
                : <><b>{expiredCount}</b> expired &middot; <b>{shortDatedCount}</b> short-dated</>}
            </span>
            <button className="btn btn--sm" onClick={() => { location.hash = "#/returns"; }}>Open Returns &rarr;</button>
          </div>
          {urgentExpiring.length > 0 && (
            <table className="tbl">
              <thead><tr><th>Medicine &amp; Batch</th><th>Exp</th><th className="ta-right">Qty</th><th>Status</th></tr></thead>
              <tbody>
                {urgentExpiring.slice(0, 8).map((b) => (
                  <tr key={b.batchId} style={{ cursor: "pointer" }} onClick={() => { location.hash = "#/returns"; }}>
                    <td>
                      <b>{b.brand || b.productId}</b>
                      <div><span className="mono">{b.batchNo}</span>{b.distributor ? <small className="muted"> · {b.distributor}</small> : null}</div>
                    </td>
                    <td>{b.exp}</td>
                    <td className="ta-right">{b.qty}</td>
                    <td><span className={"pill pill--" + b.status}>{b.status.replace(/_/g, " ")}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        <section className="pane">
          <h3>The day {date && <span className={"pill pill--" + dayState}>{dayState}</span>}</h3>

          {dayState === "none" || dayState === "closed" ? (
            <div className="day__row">
              <button className="btn btn--primary" onClick={() => run("shop.open", {}, "shop opened")}>Open shop</button>
              <span className="muted">Cold-chain must be intact before opening.</span>
            </div>
          ) : (
            <>
              <div className="day__cash">
                <div className="day__cashrow"><span>Opening float</span><b>{money(recon?.floatAmount ?? 0)}</b></div>
                <div className="day__cashrow"><span>Cash takings</span><b>{money(recon?.takings ?? 0)}</b></div>
                {summary && (
                  <div className="day__cashrow">
                    <span>Today&rsquo;s total sales ({summary.salesCount} bill{summary.salesCount === 1 ? "" : "s"})</span>
                    <b>{money(summary.salesTotal)} (Paid {money(summary.salesByMethod.paid ?? 0)} · Udhaar {money(summary.salesByMethod.udhar ?? 0)})</b>
                  </div>
                )}
                {recon && recon.status !== "opened" && recon.status !== "trading" && (
                  <div className="day__cashrow"><span>Closing count</span><b>{money(recon.closingCount)}</b></div>
                )}
                {recon && (recon.status === "reconciled" || recon.status === "closed") && (
                  <div className="day__cashrow day__cashrow--var">
                    <span>Variance</span><b>{recon.variance === 0 ? "balanced" : (recon.variance > 0 ? "+" : "") + money(recon.variance)}</b>
                  </div>
                )}
              </div>

              {dayState === "opened" && (
                <div className="day__row">
                  <label className="qty">Float (₹)<input type="number" value={floatRs} onChange={(e) => setFloatRs(Number(e.target.value))} /></label>
                  <button className="btn btn--primary" onClick={() => run("cash.setFloat", { date, amount: Math.round(floatRs * 100) }, "float set from count")}>Set opening float</button>
                </div>
              )}
              {dayState === "trading" && (
                <div className="day__row">
                  <label className="qty">Count (₹)<input type="number" value={countRs} onChange={(e) => setCountRs(Number(e.target.value))} /></label>
                  <button className="btn btn--primary" onClick={() => run("cash.count", { date, amount: Math.round(countRs * 100) }, "drawer counted")}>Count drawer</button>
                </div>
              )}
              {dayState === "counted" && (
                <div className="day__row">
                  <button className="btn btn--primary" onClick={() => run("cash.reconcile", { date }, "reconciled")}>Reconcile</button>
                </div>
              )}
              {dayState === "reconciled" && (
                <div className="day__row">
                  <button className="btn btn--primary" onClick={() => run("shop.close", { date }, "day closed")}>Close shop</button>
                </div>
              )}
            </>
          )}

          {summary && (
            <>
              <h4 className="day__h">
                {dayState === "closed" || dayState === "reconciled" || dayState === "counted"
                  ? "Closing summary & pending actions"
                  : "What needs your attention today"}
              </h4>
              {summary.actionItems.length === 0 ? (
                <div className="muted">All clear — no pending exceptions right now.</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "6px", marginBottom: "10px" }}>
                  {summary.actionItems.map((item) => (
                    <div
                      key={item.id}
                      className={"day__actionitem" + (item.priority === "high" ? " day__actionitem--high" : "")}
                    >
                      <div>
                        <div>
                          <small className="muted">{item.category} · </small>
                          <b>{item.title}</b>
                        </div>
                        <small className="muted">{item.detail}</small>
                      </div>
                      <button className="btn btn--sm" onClick={() => { location.hash = "#/" + item.route; }}>
                        {item.actionLabel} &rarr;
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}

          <h4 className="day__h">Readiness receipts</h4>
          <div className="day__receipts">
            {(status?.receipts ?? []).length === 0 && <span className="muted">None filed yet today.</span>}
            {(status?.receipts ?? []).map((r, i) => (
              <div key={i} className="day__receipt">
                <b>{r.kind === "open" ? "Opening" : "Closing"} receipt · {r.date}</b>
                <span className={r.coldOk ? "ok" : "bad"}>{r.coldOk ? (r.coldHasRecord ? "cold ok" : "cold: " + r.coldNote) : "cold excursion"}</span>
                <span className={r.floatOk ? "ok" : "muted"}>{r.floatOk ? "float set" : "float pending"}</span>
              </div>
            ))}
          </div>
          <span className="status">{msg}</span>
        </section>
      </div>
    </div>
  );
}
