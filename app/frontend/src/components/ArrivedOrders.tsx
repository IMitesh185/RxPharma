import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand } from "../ipc";
import type { ArrivedOrder } from "../types";

const TOLD: Record<string, string> = {
  queued: "message sent",
  in_person: "tell them when they come in",
  not_opted_in: "has a phone but has not agreed to messages \u2014 tell them in person",
};

/** Customers whose ordered medicine has come in. It is set aside as a note (the counter can still sell it), the
 *  customer has been messaged when they agreed to that, and the order stays here until it is collected or cancelled. */
export function ArrivedOrders({ version }: { version?: unknown }) {
  const [orders, setOrders] = useState<ArrivedOrder[]>([]);
  const [msg, setMsg] = useState("");

  const load = useCallback(async () => {
    try { setOrders((await runQuery<ArrivedOrder[]>({ name: "custorder.getArrived", params: {} })).data); setMsg(""); }
    catch { setMsg("Could not load the arrived orders."); }
  }, []);
  useEffect(() => { void load(); }, [load, version]);

  async function close(orderId: string, outcome: "collected" | "cancelled") {
    try {
      await sendCommand({ name: "custorder.close", payload: { orderId, outcome }, correlation: newCorrelation() });
      await load();
    } catch { setMsg("Could not close that order."); }
  }

  async function billAtCounter(o: ArrivedOrder) {
    if (!o.medId) return;
    try {
      const started = await sendCommand({
        name: "sale.start",
        payload: { label: o.customerName || "Customer", customerId: o.customerId || undefined },
        correlation: newCorrelation(),
      });
      const saleId = String(started.result.saleId);
      await sendCommand({
        name: "sale.addLine",
        payload: {
          saleId,
          medId: o.medId,
          batchId: o.reservedBatchId || undefined,
          qty: Math.max(1, o.reservedPacks || o.wantedPacks || 1),
          unit: "strip",
        },
        correlation: newCorrelation(),
      });
      location.hash = "#/billing";
    } catch {
      setMsg("Could not prepare counter bill for that order.");
    }
  }

  if (!orders.length && !msg) return null;
  return (
    <section className="buy__arrived" aria-label="Arrived for customers">
      <h3>Arrived for customers <span className="buy__count">{orders.length}</span></h3>
      {msg && <div role="alert" className="buy__err">{msg}</div>}
      <ul>
        {orders.map((o) => (
          <li key={o.orderId}>
            <span><b>{o.customerName || "A customer"}</b> &middot; {o.medName} &middot; {o.reservedPacks} of {o.wantedPacks} strip{o.wantedPacks === 1 ? "" : "s"} set aside
              {o.reservedBatchNo ? ` (batch ${o.reservedBatchNo})` : ""}</span>
            <small>{TOLD[o.told] ?? o.told}</small>
            <span className="buy__arrivedacts">
              {o.medId && (
                <button className="btn btn--sm" onClick={() => void billAtCounter(o)}>Bill at Counter</button>
              )}
              <button className="btn btn--sm btn--primary" onClick={() => void close(o.orderId, "collected")}>Collected</button>
              <button className="btn btn--sm btn--ghost" onClick={() => void close(o.orderId, "cancelled")}>Cancel order</button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
