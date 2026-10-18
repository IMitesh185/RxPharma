import { useCallback, useEffect, useState } from "react";
import { runQuery, type Rejection } from "../ipc";
import type {
  CustomerListView,
  DayBookReport,
  DeliveryView,
  DistributorPayable,
  PurchaseOrderView,
  ToOrderView,
} from "../types";

const money = (paise: number) =>
  "\u20b9" + (paise / 100).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

function go(route: string) {
  location.hash = "#/" + route;
}

const DELIVERY_STATE: Record<string, string> = {
  scheduled: "to send",
  dispatched: "out for delivery",
};

// The shop at a glance — what the pharmacist needs the moment they look up:
// today's takings, what's going out to distributors, what's running low, who to
// deliver to, and which orders are on the way. Every number opens the screen
// that acts on it. Colour means "look here", never decoration.
export function Dashboard() {
  const [sales, setSales] = useState<DayBookReport | null>(null);
  const [payables, setPayables] = useState<DistributorPayable[]>([]);
  const [toOrder, setToOrder] = useState<ToOrderView | null>(null);
  const [deliveries, setDeliveries] = useState<DeliveryView[]>([]);
  const [orders, setOrders] = useState<PurchaseOrderView[]>([]);
  const [names, setNames] = useState<Record<string, string>>({});
  const [err, setErr] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [s, p, l, d, o, c] = await Promise.all([
        runQuery<DayBookReport>({ name: "report.dayBook", params: {} }),
        runQuery<DistributorPayable[]>({ name: "payments.getDue", params: {} }),
        runQuery<ToOrderView>({ name: "order.getSuggestions", params: {} }),
        runQuery<DeliveryView[]>({ name: "delivery.getAll", params: {} }),
        runQuery<PurchaseOrderView[]>({ name: "order.getIncoming", params: {} }),
        runQuery<CustomerListView[]>({ name: "customer.list", params: {} }),
      ]);
      setSales(s.data);
      setPayables(p.data);
      setToOrder(l.data);
      setDeliveries(d.data);
      setOrders(o.data);
      setNames(Object.fromEntries(c.data.map((x) => [x.customerId, x.name ?? x.customerId])));
      setErr("");
    } catch (e) {
      setErr("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  const due = payables.filter((p) => p.due > 0);
  const dueTotal = due.reduce((a, p) => a + p.due, 0);
  const topPay = due.slice().sort((a, b) => b.due - a.due)[0];

  const toHandOver = deliveries.filter((d) => d.status === "scheduled" || d.status === "dispatched");

  // The dashboard tile mirrors the Buying list exactly (same query, same rows),
  // so the two numbers can never diverge. Red only when something is fully out.
  const toOrderCount = toOrder ? toOrder.rows.length : 0;
  const outCount = toOrder ? toOrder.rows.filter((r) => r.reasons.includes("out")).length : 0;

  return (
    <div className="dash">
      <div className="dash__sec">Today at a glance</div>

      <div className="dash__tiles">
        {/* Today's sales — a plain, calm fact (neutral). */}
        <button className="dash__tile" onClick={() => go("reports")}>
          <span className="dash__tilehd">
            <span className="dash__tileic dash__tileic--good dash__tileic--glyph">₹</span>
            <span className="dash__lab">Today&rsquo;s sales</span>
          </span>
          <span className="dash__big">{sales ? money(sales.total) : "\u2014"}</span>
          <span className="dash__sub">
            {sales ? `${sales.count} ${sales.count === 1 ? "bill" : "bills"}` : ""}
            {" · "}<span className="dash__go">open today&rsquo;s bills ›</span>
          </span>
        </button>

        {/* Money going OUT to distributors — amount neutral; who is next below. */}
        <button className="dash__tile" onClick={() => go("buying")}>
          <span className="dash__tilehd">
            <span className="dash__tileic dash__tileic--warn"><svg viewBox="0 0 24 24" fill="none" strokeLinecap="round" strokeLinejoin="round"><path d="M21 12V7H5a2 2 0 0 1 0-4h14v4" /><path d="M3 5v14a2 2 0 0 0 2 2h16v-5" /><path d="M18 12a2 2 0 0 0 0 4h4v-4h-4z" /></svg></span>
            <span className="dash__lab">Pay to distributors</span>
          </span>
          <span className="dash__big">{money(dueTotal)}</span>
          <span className="dash__sub">
            {due.length > 0
              ? <>to {due.length} {due.length === 1 ? "distributor" : "distributors"}{topPay ? <> · most: <b>{topPay.name}</b></> : null}</>
              : "nothing to pay right now"}
            {" · "}<span className="dash__go">open payments ›</span>
          </span>
        </button>

        {/* What to order — mirrors the Buying list; amber to plan, red only when something is out. */}
        <button className="dash__tile" onClick={() => go("buying")}>
          <span className="dash__tilehd">
            <span className={"dash__tileic " + (outCount > 0 ? "dash__tileic--bad" : toOrderCount > 0 ? "dash__tileic--warn" : "dash__tileic--neutral")}><svg viewBox="0 0 24 24" fill="none" strokeLinecap="round" strokeLinejoin="round"><path d="M5 2h14M5 22h14" /><path d="M7 2v4.2a2 2 0 0 0 .6 1.4L12 12l4.4-4.4a2 2 0 0 0 .6-1.4V2" /><path d="M17 22v-4.2a2 2 0 0 0-.6-1.4L12 12l-4.4 4.4a2 2 0 0 0-.6 1.4V22" /></svg></span>
            <span className="dash__lab">To order</span>
          </span>
          <span className={"dash__big" + (outCount > 0 ? " dash__big--bad" : toOrderCount > 0 ? " dash__big--warn" : "")}>
            {toOrder ? `${toOrderCount} ${toOrderCount === 1 ? "medicine" : "medicines"}` : "\u2014"}
          </span>
          <span className="dash__sub">
            {toOrder && toOrderCount > 0
              ? <>{toOrder.customerCount > 0 && <span className="dash__amb">{toOrder.customerCount} customer</span>}{toOrder.customerCount > 0 && toOrder.fastCount > 0 ? " · " : ""}{toOrder.fastCount > 0 && <span>{toOrder.fastCount} fast mover{toOrder.fastCount === 1 ? "" : "s"}</span>}{" · "}<span className="dash__go">review &amp; order ›</span></>
              : <>nothing to order</>}
          </span>
        </button>
      </div>

      <div className="dash__lists">
        {/* Deliveries to hand over today */}
        <section className="dash__panel">
          <header className="dash__phead">
            <span className="dash__pheadic"><svg viewBox="0 0 24 24" fill="none"><circle cx="6" cy="18" r="2.2" /><circle cx="18" cy="18" r="2.2" /><path d="M8.2 18h7.6M18 18l-3-9h-3M4 7h4l2 6" /></svg></span>
            <h3>Deliveries today</h3>
            {toHandOver.length > 0 && <span className="dash__count">{toHandOver.length}</span>}
            <span className="dash__muted">to hand over today</span>
            <button className="dash__new" onClick={() => go("delivery")}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}><path d="M12 5v14M5 12h14" /></svg>
              New
            </button>
          </header>
          <div className="dash__scroll">
          {toHandOver.length === 0 && <div className="dash__empty">Nothing to hand over today.</div>}
          {toHandOver.map((d) => {
            const initials = (names[d.customerId] ?? d.customerId).split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase();
            return (
              <button className="dash__row" key={d.deliveryId} onClick={() => go("delivery")}>
                <span className="dash__ava">{initials}</span>
                <span className="dash__rt">
                  <span className="dash__nm">{names[d.customerId] ?? d.customerId}</span>
                  <span className="dash__rsub">{money(d.total)}{d.byTime ? ` · ${d.byTime}` : ""} · {DELIVERY_STATE[d.status] ?? d.status}</span>
                </span>
                <svg className="dash__chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}><path d="M9 6l6 6-6 6" /></svg>
              </button>
            );
          })}
          </div>
        </section>

        {/* Orders on the way — open to import the bill (Buying). */}
        <section className="dash__panel">
          <header className="dash__phead">
            <span className="dash__pheadic"><svg viewBox="0 0 24 24" fill="none"><path d="M3 7l9-4 9 4-9 4-9-4z" /><path d="M3 7v10l9 4 9-4V7" /></svg></span>
            <h3>Orders coming in</h3>
            {orders.length > 0 && <span className="dash__count">{orders.length}</span>}
            <span className="dash__muted">open to import the bill</span>
            <button className="dash__link" onClick={() => go("buying")}>Buying ›</button>
          </header>
          <div className="dash__scroll">
          {orders.length === 0 && <div className="dash__empty">No orders on the way.</div>}
          {orders.map((o) => (
            <button className="dash__row" key={o.poId} onClick={() => go("buying")}>
              <span className="dash__sq">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.6}><path d="M3 7l9-4 9 4-9 4-9-4z" /><path d="M3 7v10l9 4 9-4V7" /></svg>
              </span>
              <span className="dash__rt">
                <span className="dash__nm">{o.distributor}</span>
                <span className="dash__rsub">{o.lines.length} {o.lines.length === 1 ? "item" : "items"} · import bill when it arrives</span>
              </span>
              <svg className="dash__chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}><path d="M9 6l6 6-6 6" /></svg>
            </button>
          ))}
          </div>
        </section>
      </div>

      {err && <div className="dash__err">{err}</div>}
    </div>
  );
}
