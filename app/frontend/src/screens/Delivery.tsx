import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { ArrivedOrder, CustomerListView, DeliveryView } from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const BLANK = { customerId: "", patientId: "", medId: "", qty: 1, price: 0, byTime: "" };

// W8 · Delivery — the blind hand-off. An order is scheduled, dispatched,
// handed over, and settled. Whoever actually receives it — a neighbour, a child
// (the proxy) — is recorded distinct from the patient, so the chain of custody
// stays honest. Dispatch nudges the customer over WhatsApp (opt-in only).
export function Delivery() {
  const [rows, setRows] = useState<DeliveryView[]>([]);
  const [requests, setRequests] = useState<ArrivedOrder[]>([]);
  const [customers, setCustomers] = useState<CustomerListView[]>([]);
  const [form, setForm] = useState({ ...BLANK });
  const [addOpen, setAddOpen] = useState(false);
  const [proxy, setProxy] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [r, reqs, cs] = await Promise.all([
        runQuery<DeliveryView[]>({ name: "delivery.getAll", params: {} }),
        runQuery<ArrivedOrder[]>({ name: "custorder.getRequests", params: {} }).catch(() => ({ data: [] as ArrivedOrder[] })),
        runQuery<CustomerListView[]>({ name: "customer.list", params: {} }).catch(() => ({ data: [] as CustomerListView[] })),
      ]);
      setRows(r.data);
      setRequests(Array.isArray(reqs.data) ? reqs.data : []);
      setCustomers(cs.data ?? []);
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
    if (!form.customerId.trim() || !form.medId.trim()) {
      setMsg("Select a customer and enter the medicine.");
      return;
    }
    try {
      const r = await sendCommand({
        name: "delivery.schedule",
        payload: {
          customerId: form.customerId.trim(),
          patientId: form.patientId.trim() || null,
          items: [{ medId: form.medId.trim(), qty: Math.max(1, form.qty), price: Math.round(Math.max(0, form.price) * 100) }],
          byTime: form.byTime.trim(),
        },
        correlation: newCorrelation(),
      });
      setMsg(`Scheduled — total ${money(r.result.total as number)}`);
      setForm({ ...BLANK });
      setAddOpen(false);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  function handover(deliveryId: string) {
    const receiver = (proxy[deliveryId] || "").trim();
    if (!receiver) { setMsg("Enter who received the delivery."); return; }
    run("delivery.recordProxyHandover", { deliveryId, receiver }, "Handover recorded.");
    setProxy({ ...proxy, [deliveryId]: "" });
  }

  const customerNames = Object.fromEntries(customers.map((c) => [c.customerId, c.name || c.customerId]));

  return (
    <div className="dlv">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Deliveries</h1>
          <p className="page-head__sub">Schedule home deliveries, record who received them, and settle payment.</p>
        </div>
        <div className="page-head__acts">
          {msg && <span className="status">{msg}</span>}
          <button className="btn btn--primary" onClick={() => setAddOpen((o) => !o)}>
            {addOpen ? "Close" : "+ Schedule delivery"}
          </button>
        </div>
      </header>

      {addOpen && (
        <section className="pane dlv__drawer">
          <h3>Schedule a delivery</h3>
          <span className="muted">Promise a delivery window; the receiver at the door can differ from the patient.</span>
          <div className="dlv__form">
            <div className="dlv__formrow">
              <label>Customer
                <input list="rx-dlv-customers" value={form.customerId} onChange={(e) => setForm({ ...form, customerId: e.target.value })} placeholder="Select or type customer" autoFocus />
                <datalist id="rx-dlv-customers">
                  {customers.map((c) => <option key={c.customerId} value={c.customerId}>{c.name}{c.phone ? ` · ${c.phone}` : ""}</option>)}
                </datalist>
              </label>
              <label>Patient (optional)<input value={form.patientId} onChange={(e) => setForm({ ...form, patientId: e.target.value })} placeholder="If different" /></label>
              <label>Deliver by<input value={form.byTime} onChange={(e) => setForm({ ...form, byTime: e.target.value })} placeholder="e.g. by 6 pm" /></label>
            </div>
            <div className="dlv__formrow">
              <label>Medicine<input value={form.medId} onChange={(e) => setForm({ ...form, medId: e.target.value })} placeholder="e.g. Dolo 650" /></label>
              <label>Qty<input type="number" min={1} value={form.qty} onChange={(e) => setForm({ ...form, qty: Number(e.target.value) })} /></label>
              <label>Amount (₹)<input type="number" min={0} value={form.price || ""} onChange={(e) => setForm({ ...form, price: Number(e.target.value) })} placeholder="0" /></label>
            </div>
            <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end" }}>
              <button className="btn" onClick={() => setAddOpen(false)}>Cancel</button>
              <button className="btn btn--primary" onClick={schedule}>Save delivery</button>
            </div>
          </div>
        </section>
      )}

      <section className="pane" style={{ flex: 1, minHeight: 0, overflow: "auto", display: "grid", gap: "1.25rem", alignContent: "start" }}>
        <div>
          <h3>Customer Requests ({requests.length})</h3>
          <div className="dlv__list">
            {requests.length === 0 && <span className="muted">No active customer requests right now.</span>}
            {requests.map((req) => {
              const qtyLabel = `${req.displayQty ?? req.wantedPacks ?? req.qty} ${req.unit || "unit"}${(req.displayQty ?? req.qty) === 1 ? "" : "s"}`;
              const delta = req.mrpDelta ?? 0;
              return (
                <div key={req.orderId} className="dlv__card">
                  <div className="dlv__head">
                    <b>{req.customerName || "General"} · {req.medName} ({qtyLabel})</b>
                    <span className={"pill pill--" + req.status}>{req.status}</span>
                  </div>
                  <div className="dlv__meta">
                    {(req.estimatedMrp ?? 0) > 0 && (
                      <span>Est. MRP: <b>{money(req.estimatedMrp ?? 0)}</b> (Total {money(req.estimatedTotal ?? 0)})</span>
                    )}
                    {req.upfrontPaid && (
                      <span className="ok"><b>Paid upfront: {money(req.paidAmount ?? 0)}</b></span>
                    )}
                    {(req.revisedMrp ?? 0) > 0 && (
                      <span>
                        Revised MRP: <b>{money(req.revisedMrp ?? 0)}</b> (Total {money(req.revisedTotal ?? 0)})
                      </span>
                    )}
                  </div>
                  {req.checkFloatingBill && (
                    <div className="pill pill--short_dated" style={{ justifySelf: "start" }}>
                      Check floating bill #{req.floatingInvoiceNo} ({req.floatingDistributor}) first — new MRP {money(req.revisedMrp ?? 0)}
                    </div>
                  )}
                  {delta !== 0 && (
                    <div className={delta > 0 ? "bad" : "ok"} style={{ fontSize: "0.86rem", fontWeight: 650 }}>
                      {delta > 0
                        ? `Customer owes ${money(delta)} more`
                        : `Shop owes / refund ${money(Math.abs(delta))}`}
                    </div>
                  )}
                  <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                    <button
                      className="btn btn--sm btn--primary"
                      onClick={() => run("custorder.close", { orderId: req.orderId, outcome: "collected" }, "Marked collected")}
                    >
                      Mark Collected
                    </button>
                    <button
                      className="btn btn--sm btn--ghost"
                      onClick={() => run("custorder.close", { orderId: req.orderId, outcome: "cancelled" }, "Request cancelled")}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div>
          <h3>Home Deliveries ({rows.length})</h3>
          <div className="dlv__list">
            {rows.length === 0 && <span className="muted">No deliveries scheduled right now.</span>}
            {rows.map((d) => (
              <div key={d.deliveryId} className={"dlv__card dlv__card--" + d.status}>
                <div className="dlv__head">
                  <b>{customerNames[d.customerId] ?? d.customerId}</b>
                  <span className={"pill pill--" + d.status}>{d.status}</span>
                </div>
                <div className="dlv__meta">
                  <span className="muted">{d.byTime || "—"}</span>
                  <b>{money(d.total)}</b>
                  {d.patientId && <span className="muted">Patient: {d.patientId}</span>}
                  {d.receiver && <span className="ok">Received by {d.receiver}</span>}
                  {d.method && <span className="muted">· {d.method}</span>}
                </div>
                {d.status === "scheduled" && (
                  <div><button className="btn btn--sm btn--primary" onClick={() => run("delivery.dispatch", { deliveryId: d.deliveryId }, "Dispatched")}>Dispatch</button></div>
                )}
                {d.status === "dispatched" && (
                  <div className="dlv__proxy">
                    <input placeholder="Who received it?" value={proxy[d.deliveryId] ?? ""}
                      onChange={(e) => setProxy({ ...proxy, [d.deliveryId]: e.target.value })} />
                    <button className="btn btn--sm btn--primary" onClick={() => handover(d.deliveryId)}>Record handover</button>
                  </div>
                )}
                {d.status === "delivered" && (
                  <div className="dlv__settle">
                    <button className="btn btn--sm" onClick={() => run("delivery.settle", { deliveryId: d.deliveryId, method: "cash" }, "Settled — Cash")}>Cash</button>
                    <button className="btn btn--sm" onClick={() => run("delivery.settle", { deliveryId: d.deliveryId, method: "upi" }, "Settled — UPI")}>UPI</button>
                    <button className="btn btn--sm btn--primary" onClick={() => run("delivery.settle", { deliveryId: d.deliveryId, method: "udhar" }, "Settled — Udhaar")}>Udhaar</button>
                  </div>
                )}
                {d.status === "settled" && <span className="ok">✓ Settled</span>}
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
