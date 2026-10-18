import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { ColdStateView, ExpiringBatchView, ReadinessStatusView } from "../types";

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

  return (
    <div className="day">
      <div className="day__grid">
        <section className="pane">
          <h3>Cold chain</h3>
          <div className={"cold " + (excursion ? "cold--bad" : cold?.hasRecord ? "cold--ok" : "cold--silent")}>
            <div className="cold__state">
              {excursion ? "Excursion — non-dispensable until dispositioned" : cold?.hasRecord ? "Intact" : "No overnight cold record"}
            </div>
            <div className="muted">
              {cold?.lastReading
                ? `last: ${cold.lastReading.tempC === null ? "attested intact" : cold.lastReading.tempC + "\u00b0C"} \u00b7 ${cold.lastReading.takenAt.slice(0, 19).replace("T", " ")}`
                : "the sensor has no reading — honest silence, never a fabricated OK"}
            </div>
          </div>
          <div className="day__row">
            <label className="qty">temp °C<input type="number" value={tempC} onChange={(e) => setTempC(Number(e.target.value))} /></label>
            <button className="btn" onClick={() => run("coldchain.recordReading", { tempC }, "reading recorded")}>Record reading</button>
            <button className="btn" onClick={() => run("coldchain.confirmIntact", {}, "attested intact")}>Confirm intact</button>
          </div>
          {excursion && (
            <div className="day__row">
              <span className="muted">Disposition the excursion to unblock opening:</span>
              <button className="btn" onClick={() => run("coldchain.disposition", { disposition: "held", note: "held for judgement" }, "held")}>Hold</button>
              <button className="btn btn--primary" onClick={() => run("coldchain.disposition", { disposition: "disposed", note: "discarded" }, "disposed")}>Dispose</button>
            </div>
          )}

          <h3 className="day__h">Expiry</h3>
          <table className="tbl">
            <thead><tr><th>batch</th><th>exp</th><th className="ta-right">qty</th><th>status</th></tr></thead>
            <tbody>
              {expiring.map((b) => (
                <tr key={b.batchId}>
                  <td className="mono">{b.batchNo}</td>
                  <td>{b.exp}</td>
                  <td className="ta-right">{b.qty}</td>
                  <td><span className={"pill pill--" + b.status}>{b.status.replace(/_/g, " ")}</span></td>
                </tr>
              ))}
              {expiring.length === 0 && <tr><td colSpan={4} className="muted">No stock on the shelf.</td></tr>}
            </tbody>
          </table>
        </section>

        <section className="pane">
          <h3>The day {date && <span className={"pill pill--" + dayState}>{dayState}</span>}</h3>

          {dayState === "none" || dayState === "closed" ? (
            <div className="day__row">
              <button className="btn btn--primary" onClick={() => run("shop.open", {}, "shop opened")}>Open shop</button>
              <span className="muted">Opening is blocked over an unresolved cold excursion (O-2).</span>
            </div>
          ) : (
            <>
              <div className="day__cash">
                <div className="day__cashrow"><span>Opening float</span><b>{money(recon?.floatAmount ?? 0)}</b></div>
                <div className="day__cashrow"><span>Cash takings</span><b>{money(recon?.takings ?? 0)}</b></div>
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
                  <label className="qty">float (₹)<input type="number" value={floatRs} onChange={(e) => setFloatRs(Number(e.target.value))} /></label>
                  <button className="btn btn--primary" onClick={() => run("cash.setFloat", { date, amount: Math.round(floatRs * 100) }, "float set from count")}>Set opening float</button>
                </div>
              )}
              {dayState === "trading" && (
                <div className="day__row">
                  <label className="qty">count (₹)<input type="number" value={countRs} onChange={(e) => setCountRs(Number(e.target.value))} /></label>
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

          <h3 className="day__h">Readiness receipts</h3>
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
