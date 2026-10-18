import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { DeliveryView } from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const BLANK = { customerId: "cust-verma", patientId: "", medId: "prod-dolo", qty: 2, price: 30, byTime: "by 6pm" };

// W8 · Delivery — the blind hand-off (Ch18). An order is scheduled, dispatched,
// handed over, and settled. Whoever actually receives it — a neighbour, a child
// (the proxy) — is recorded distinct from the patient, so the chain of custody
// stays honest. Dispatch nudges the customer over WhatsApp (opt-in only).
export function Delivery() {
  const [rows, setRows] = useState<DeliveryView[]>([]);
  const [form, setForm] = useState({ ...BLANK });
  const [proxy, setProxy] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const r = await runQuery<DeliveryView[]>({ name: "delivery.getAll", params: {} });
      setRows(r.data);
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 4000);
    return () => clearInterval(t);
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

  async function schedule() {
    try {
      const r = await sendCommand({
        name: "delivery.schedule",
        payload: {
          customerId: form.customerId,
          patientId: form.patientId || null,
          items: [{ medId: form.medId, qty: form.qty, price: Math.round(form.price * 100) }],
          byTime: form.byTime,
        },
        correlation: newCorrelation(),
      });
      setMsg(`scheduled — total ${money(r.result.total as number)}`);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  function handover(deliveryId: string) {
    const receiver = (proxy[deliveryId] || "").trim();
    if (!receiver) { setMsg("enter who received it"); return; }
    run("delivery.recordProxyHandover", { deliveryId, receiver }, "proxy handover recorded — distinct from patient");
    setProxy({ ...proxy, [deliveryId]: "" });
  }

  return (
    <div className="dlv">
      <div className="dlv__grid">
        <section className="pane">
          <h3>Schedule a delivery</h3>
          <span className="muted">Promise a window; the patient and the receiver can differ (Ch18).</span>
          <div className="dlv__form">
            <label>customer<input value={form.customerId} onChange={(e) => setForm({ ...form, customerId: e.target.value })} /></label>
            <label>patient (optional)<input value={form.patientId} onChange={(e) => setForm({ ...form, patientId: e.target.value })} /></label>
            <div className="dlv__formrow">
              <label>product<input value={form.medId} onChange={(e) => setForm({ ...form, medId: e.target.value })} /></label>
              <label>qty<input type="number" value={form.qty} onChange={(e) => setForm({ ...form, qty: Number(e.target.value) })} /></label>
              <label>price (₹)<input type="number" value={form.price} onChange={(e) => setForm({ ...form, price: Number(e.target.value) })} /></label>
            </div>
            <label>by when<input value={form.byTime} onChange={(e) => setForm({ ...form, byTime: e.target.value })} /></label>
            <button className="btn btn--primary" onClick={schedule}>Schedule delivery</button>
          </div>
          <span className="status">{msg}</span>
        </section>

        <section className="pane">
          <h3>Deliveries</h3>
          <span className="muted">Schedule → dispatch → proxy handover → settle.</span>
          <div className="dlv__list">
            {rows.length === 0 && <span className="muted">No deliveries yet.</span>}
            {rows.map((d) => (
              <div key={d.deliveryId} className={"dlv__card dlv__card--" + d.status}>
                <div className="dlv__head">
                  <b>{d.customerId}</b>
                  <span className={"pill pill--" + d.status}>{d.status}</span>
                </div>
                <div className="dlv__meta">
                  <span className="muted">{d.byTime || "—"}</span>
                  <span>{money(d.total)}</span>
                  {d.patientId && <span className="muted">patient {d.patientId}</span>}
                  {d.receiver && <span className="ok">received by {d.receiver}</span>}
                  {d.method && <span className="muted">· {d.method}</span>}
                </div>
                {d.status === "scheduled" && (
                  <button className="btn btn--sm btn--primary" onClick={() => run("delivery.dispatch", { deliveryId: d.deliveryId }, "dispatched — courier nudge sent if opted in")}>Dispatch</button>
                )}
                {d.status === "dispatched" && (
                  <div className="dlv__proxy">
                    <input placeholder="who received it?" value={proxy[d.deliveryId] ?? ""}
                      onChange={(e) => setProxy({ ...proxy, [d.deliveryId]: e.target.value })} />
                    <button className="btn btn--sm btn--primary" onClick={() => handover(d.deliveryId)}>Record handover</button>
                  </div>
                )}
                {d.status === "delivered" && (
                  <div className="dlv__settle">
                    <button className="btn btn--sm" onClick={() => run("delivery.settle", { deliveryId: d.deliveryId, method: "cash" }, "settled — cash")}>Cash</button>
                    <button className="btn btn--sm" onClick={() => run("delivery.settle", { deliveryId: d.deliveryId, method: "upi" }, "settled — UPI")}>UPI</button>
                    <button className="btn btn--sm btn--primary" onClick={() => run("delivery.settle", { deliveryId: d.deliveryId, method: "udhar" }, "settled — added to udhar")}>Udhar</button>
                  </div>
                )}
                {d.status === "settled" && <span className="ok">✓ settled</span>}
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
