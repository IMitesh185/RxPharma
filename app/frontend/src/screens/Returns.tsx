import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { ExpiringBatchView, ReturnView } from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const RETURN_WINDOW_DAYS = 90;

function daysToExp(exp: string): number {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Math.round((new Date(exp + "T00:00:00").getTime() - today.getTime()) / 86_400_000);
}

// One of three words for a lot near its end: "return" (in window), "dispose"
// (already expired), or "sell" (still too far out to send back).
function fate(b: ExpiringBatchView): "return" | "dispose" | "sell" {
  if (b.status === "expired" || daysToExp(b.exp) < 0) return "dispose";
  if (daysToExp(b.exp) <= RETURN_WINDOW_DAYS) return "return";
  return "sell";
}

// W6 · Returns — the three fates of a short-dated lot. Inside the return window a
// lot can go back to its distributor for credit (prepare → dispatch → accept);
// once expired it is disposed lawfully and never returns to saleable (INV-4).
// The accepted credit lands in Distributor Credit, ready to apply against a bill.
export function Returns() {
  const [lots, setLots] = useState<ExpiringBatchView[]>([]);
  const [returns, setReturns] = useState<ReturnView[]>([]);
  const [credit, setCredit] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [ex, rt] = await Promise.all([
        runQuery<ExpiringBatchView[]>({ name: "inventory.getExpiring", params: {} }),
        runQuery<ReturnView[]>({ name: "inventory.getReturns", params: {} }),
      ]);
      setLots(ex.data);
      setReturns(rt.data);
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function run(name: string, payload: Record<string, unknown>, ok: string) {
    try {
      await sendCommand({ name, payload, correlation: newCorrelation() });
      setMsg(ok);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  return (
    <div className="ret">
      <div className="ret__grid">
        <section className="pane">
          <h3>Lots near their end</h3>
          <span className="muted">A short-dated lot has three fates: sell it, send it back for credit, or dispose it once expired (O-7).</span>

          <table className="tbl ret__lots">
            <thead>
              <tr><th>batch</th><th>expires</th><th className="ta-right">qty</th><th>status</th><th>fate</th><th></th></tr>
            </thead>
            <tbody>
              {lots.map((b) => {
                const f = fate(b);
                const d = daysToExp(b.exp);
                return (
                  <tr key={b.batchId}>
                    <td><span className="mono">{b.batchNo}</span><span className="muted"> · {b.productId}</span></td>
                    <td>{b.exp}<span className="muted"> ({d < 0 ? "expired" : d + "d"})</span></td>
                    <td className="ta-right">{b.qty}</td>
                    <td><span className={"pill pill--" + b.status}>{b.status.replace("_", "-")}</span></td>
                    <td><span className={"fate fate--" + f}>{f}</span></td>
                    <td className="ta-right">
                      {f === "return" && <button className="btn btn--sm btn--primary" onClick={() => run("inventory.prepareReturn", { batchId: b.batchId }, "return prepared \u2014 ready to dispatch")}>Return</button>}
                      {f === "dispose" && <button className="btn btn--sm btn--danger" onClick={() => run("inventory.dispose", { batchId: b.batchId, reason: "expired" }, "disposed \u2014 removed from saleable stock")}>Dispose</button>}
                      {f === "sell" && <span className="muted">keep selling</span>}
                    </td>
                  </tr>
                );
              })}
              {lots.length === 0 && <tr><td colSpan={6} className="muted">No lots near expiry.</td></tr>}
            </tbody>
          </table>
          <span className="status">{msg}</span>
        </section>

        <section className="pane">
          <h3>Return consignments</h3>
          <span className="muted">Prepare → dispatch to the distributor → accept the credit note they issue.</span>

          <div className="ret__cons">
            {returns.length === 0 && <span className="muted">No returns in flight.</span>}
            {returns.map((r) => (
              <div key={r.returnId} className={"ret__con ret__con--" + r.status}>
                <div className="ret__conhead">
                  <b>{r.distributor || "unknown distributor"}</b>
                  <span className={"pill pill--" + r.status}>{r.status}</span>
                </div>
                <div className="ret__conmeta">
                  <span className="mono">{r.batchId.slice(0, 10)}…</span>
                  <span className="muted">qty {r.qty}</span>
                  {r.credit > 0 && <span className="ok">credit {money(r.credit)}</span>}
                </div>
                {r.status === "prepared" && (
                  <button className="btn btn--sm btn--primary" onClick={() => run("inventory.dispatchReturn", { returnId: r.returnId }, "dispatched to distributor")}>Dispatch</button>
                )}
                {r.status === "dispatched" && (
                  <div className="ret__accept">
                    <label>credit (₹)<input type="number" value={credit[r.returnId] ?? ""} placeholder="0" onChange={(e) => setCredit({ ...credit, [r.returnId]: e.target.value })} /></label>
                    <button className="btn btn--sm btn--primary" onClick={() => run("return.accept", { returnId: r.returnId, credit: Math.round(Number(credit[r.returnId] || 0) * 100) }, "credit accepted \u2014 posted to Distributor Credit")}>Accept credit</button>
                  </div>
                )}
                {r.status === "accepted" && <span className="ok">✓ credited {money(r.credit)}</span>}
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
