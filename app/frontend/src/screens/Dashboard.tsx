import { useCallback, useEffect, useState } from "react";
import { runQuery, type Rejection } from "../ipc";
import type {
  ArrivedOrder,
  CustomerListView,
  DayBookReport,
  DeliveryView,
  DistributorPayable,
  PurchaseOrderView,
  ReceivableView,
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
  scheduled: "To send",
  dispatched: "Out for delivery",
};

// The shop at a glance — what the pharmacist needs the moment they look up:
// today's takings, customer udhaar to collect, what's going out to distributors,
// what's running low, who to deliver to, and which orders are on the way.
export function Dashboard() {
  const [sales, setSales] = useState<DayBookReport | null>(null);
  const [receivables, setReceivables] = useState<ReceivableView[]>([]);
  const [payables, setPayables] = useState<DistributorPayable[]>([]);
  const [toOrder, setToOrder] = useState<ToOrderView | null>(null);
  const [deliveries, setDeliveries] = useState<DeliveryView[]>([]);
  const [customerRequests, setCustomerRequests] = useState<ArrivedOrder[]>([]);
  const [orders, setOrders] = useState<PurchaseOrderView[]>([]);
  const [names, setNames] = useState<Record<string, string>>({});
  const [err, setErr] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [s, p, l, d, reqs, o, c, u] = await Promise.all([
        runQuery<DayBookReport>({ name: "report.dayBook", params: {} }),
        runQuery<DistributorPayable[]>({ name: "payments.getDue", params: {} }),
        runQuery<ToOrderView>({ name: "order.getSuggestions", params: {} }),
        runQuery<DeliveryView[]>({ name: "delivery.getAll", params: {} }),
        runQuery<ArrivedOrder[]>({ name: "custorder.getRequests", params: {} }).catch(() => ({ data: [] as ArrivedOrder[] })),
        runQuery<PurchaseOrderView[]>({ name: "order.getIncoming", params: {} }),
        runQuery<CustomerListView[]>({ name: "customer.list", params: {} }),
        runQuery<ReceivableView[]>({ name: "customer.getReceivables", params: {} }).catch(() => ({ data: [] as ReceivableView[] })),
      ]);
      setSales(s.data);
      setPayables(p.data);
      setToOrder(l.data);
      setDeliveries(d.data);
      setCustomerRequests(Array.isArray(reqs.data) ? reqs.data : []);
      setOrders(o.data);
      setNames(Object.fromEntries(c.data.map((x) => [x.customerId, x.name ?? x.customerId])));
      setReceivables(u.data ?? []);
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

  const udharOpen = receivables.filter((r) => r.balance > 0);
  const udharTotal = udharOpen.reduce((a, r) => a + r.balance, 0);

  const toHandOver = deliveries.filter((d) => d.status === "scheduled" || d.status === "dispatched");

  // The dashboard tile mirrors the Buying list exactly (same query, same rows),
  // so the two numbers can never diverge. Red only when something is fully out.
  const toOrderCount = toOrder ? toOrder.rows.length : 0;
  const outCount = toOrder ? toOrder.rows.filter((r) => r.reasons.includes("out")).length : 0;

  return (
    <div className="dash">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Today at a glance</h1>
          <p className="page-head__sub">Today&rsquo;s collection, pending accounts, deliveries, and incoming stock</p>
        </div>
        <div className="page-head__acts">
          <button type="button" className="btn btn--primary" onClick={() => go("billing")}>
            <span>Go to Selling Counter</span>
            <span aria-hidden="true">&rarr;</span>
          </button>
        </div>
      </header>

      <div className="dash__tiles">
        {/* 1. Today's sales collection */}
        <button type="button" className="dash__tile dash__tile--emerald" onClick={() => go("bills")}>
          <span className="dash__tilehd">
            <span className="dash__tileic dash__tileic--good dash__tileic--glyph">₹</span>
            <span className="dash__lab">Today&rsquo;s sales</span>
          </span>
          <span className="dash__big">{sales ? money(sales.total) : "\u2014"}</span>
          <span className="dash__sub">
            {sales ? `Across ${sales.count} ${sales.count === 1 ? "bill" : "bills"} today` : "Loading today's bills"}
          </span>
          <span className="dash__action">See today&rsquo;s bills &rarr;</span>
        </button>

        {/* 2. Customer Udhaar to collect */}
        <button type="button" className="dash__tile dash__tile--ochre" onClick={() => go("udhar")}>
          <span className="dash__tilehd">
            <span className="dash__tileic dash__tileic--warn">
              <svg viewBox="0 0 24 24" fill="none" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="6" width="18" height="13" rx="2" /><path d="M3 10h18M16 14.5h2" /></svg>
            </span>
            <span className="dash__lab">Udhaar to collect</span>
          </span>
          <span className="dash__big">{money(udharTotal)}</span>
          <span className="dash__sub">
            {udharOpen.length > 0
              ? `Pending from ${udharOpen.length} ${udharOpen.length === 1 ? "customer" : "customers"}`
              : "No pending customer udhaar"}
          </span>
          <span className="dash__action">Open customer udhaar &rarr;</span>
        </button>

        {/* 3. Money going out to distributors */}
        <button type="button" className="dash__tile dash__tile--indigo" onClick={() => go("distributors")}>
          <span className="dash__tilehd">
            <span className="dash__tileic dash__tileic--indigo">
              <svg viewBox="0 0 24 24" fill="none" strokeLinecap="round" strokeLinejoin="round"><path d="M21 12V7H5a2 2 0 0 1 0-4h14v4" /><path d="M3 5v14a2 2 0 0 0 2 2h16v-5" /><path d="M18 12a2 2 0 0 0 0 4h4v-4h-4z" /></svg>
            </span>
            <span className="dash__lab">Pay to distributors</span>
          </span>
          <span className="dash__big">{money(dueTotal)}</span>
          <span className="dash__sub">
            {due.length > 0
              ? <>To {due.length} {due.length === 1 ? "distributor" : "distributors"}{topPay ? <> &middot; <b>{topPay.name}</b></> : null}</>
              : "Nothing due right now"}
          </span>
          <span className="dash__action">Distributor accounts &rarr;</span>
        </button>

        {/* 4. Shortbook / What to order */}
        <button type="button" className={"dash__tile " + (outCount > 0 ? "dash__tile--crimson" : "dash__tile--ochre")} onClick={() => go("buying")}>
          <span className="dash__tilehd">
            <span className={"dash__tileic " + (outCount > 0 ? "dash__tileic--bad" : toOrderCount > 0 ? "dash__tileic--warn" : "dash__tileic--neutral")}>
              <svg viewBox="0 0 24 24" fill="none" strokeLinecap="round" strokeLinejoin="round"><path d="M5 2h14M5 22h14" /><path d="M7 2v4.2a2 2 0 0 0 .6 1.4L12 12l4.4-4.4a2 2 0 0 0 .6-1.4V2" /><path d="M17 22v-4.2a2 2 0 0 0-.6-1.4L12 12l-4.4 4.4a2 2 0 0 0-.6 1.4V22" /></svg>
            </span>
            <span className="dash__lab">Items to order</span>
          </span>
          <span className={"dash__big" + (outCount > 0 ? " dash__big--bad" : toOrderCount > 0 ? " dash__big--warn" : "")}>
            {toOrder ? `${toOrderCount} ${toOrderCount === 1 ? "medicine" : "medicines"}` : "\u2014"}
          </span>
          <span className="dash__sub">
            {toOrder && toOrderCount > 0
              ? <>{toOrder.customerCount > 0 && <span className="dash__amb">{toOrder.customerCount} customer</span>}{toOrder.customerCount > 0 && toOrder.fastCount > 0 ? " · " : ""}{toOrder.fastCount > 0 && <span>{toOrder.fastCount} fast mover{toOrder.fastCount === 1 ? "" : "s"}</span>}</>
              : "Stock levels look healthy"}
          </span>
          <span className="dash__action">Review &amp; place order &rarr;</span>
        </button>
      </div>

      <div className="dash__lists">
        {/* Deliveries to hand over today */}
        <section className="dash__panel">
          <header className="dash__phead">
            <span className="dash__pheadic"><svg viewBox="0 0 24 24" fill="none"><circle cx="6" cy="18" r="2.2" /><circle cx="18" cy="18" r="2.2" /><path d="M8.2 18h7.6M18 18l-3-9h-3M4 7h4l2 6" /></svg></span>
            <h3>Deliveries &amp; customer requests</h3>
            {(toHandOver.length + customerRequests.length) > 0 && <span className="dash__count">{toHandOver.length + customerRequests.length}</span>}
            <button type="button" className="dash__new" onClick={() => go("delivery")}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}><path d="M12 5v14M5 12h14" /></svg>
              New Delivery
            </button>
          </header>
          <div className="dash__scroll">
            {toHandOver.length === 0 && customerRequests.length === 0 && <div className="dash__empty">No home deliveries or customer requests waiting right now.</div>}
            {toHandOver.slice(0, 8).map((d) => {
              const initials = (names[d.customerId] ?? d.customerId).split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase();
              return (
                <button type="button" className="dash__row" key={d.deliveryId} onClick={() => go("delivery")}>
                  <span className="dash__ava">{initials}</span>
                  <span className="dash__rt">
                    <span className="dash__nm">{names[d.customerId] ?? d.customerId}</span>
                    <span className="dash__rsub"><b>{money(d.total)}</b>{d.byTime ? ` · ${d.byTime}` : ""} · {DELIVERY_STATE[d.status] ?? d.status}</span>
                  </span>
                  <span className="dash__rowbtn">Open &rarr;</span>
                </button>
              );
            })}
            {customerRequests.slice(0, 8).map((req) => {
              const cname = req.customerName || "General";
              const initials = cname.split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase() || "RQ";
              const qtyLabel = `${req.displayQty ?? req.wantedPacks ?? req.qty} ${req.unit || "unit"}${(req.displayQty ?? req.qty) === 1 ? "" : "s"}`;
              const delta = req.mrpDelta ?? 0;
              return (
                <button type="button" className="dash__row" key={req.orderId} onClick={() => go("delivery")}>
                  <span className="dash__ava">{initials}</span>
                  <span className="dash__rt">
                    <span className="dash__nm">{cname} · {req.medName} ({qtyLabel})</span>
                    <span className="dash__rsub">
                      {req.upfrontPaid ? <b>Paid {money(req.paidAmount ?? 0)}</b> : (req.estimatedTotal ? `Est. ${money(req.estimatedTotal)}` : "Request")}
                      {req.checkFloatingBill ? <b className="dash__amb"> · Check floating bill {req.floatingInvoiceNo}</b> : null}
                      {delta > 0 ? <b className="dash__amb"> · Owes +{money(delta)}</b> : delta < 0 ? <b> · Refund {money(Math.abs(delta))}</b> : null}
                      {` · ${req.status}`}
                    </span>
                  </span>
                  <span className="dash__rowbtn">Open &rarr;</span>
                </button>
              );
            })}
            {(toHandOver.length + customerRequests.length) > 12 && (
              <div className="dash__scrollfoot">
                <button type="button" className="btn btn--sm" onClick={() => go("delivery")}>View all deliveries &amp; requests &rarr;</button>
              </div>
            )}
          </div>
        </section>

        {/* Orders on the way — open to import the bill */}
        <section className="dash__panel">
          <header className="dash__phead">
            <span className="dash__pheadic"><svg viewBox="0 0 24 24" fill="none"><path d="M3 7l9-4 9 4-9 4-9-4z" /><path d="M3 7v10l9 4 9-4V7" /></svg></span>
            <h3>Orders coming in</h3>
            {orders.length > 0 && <span className="dash__count">{orders.length}</span>}
            <button type="button" className="dash__link" onClick={() => go("buying")}>Open Buying &rarr;</button>
          </header>
          <div className="dash__scroll">
            {orders.length === 0 && <div className="dash__empty">No purchase orders waiting to arrive.</div>}
            {orders.slice(0, 12).map((o) => (
              <button type="button" className="dash__row" key={o.poId} onClick={() => go(o.status === "draft" ? "buying" : "receiving")}>
                <span className="dash__sq">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7}><path d="M3 7l9-4 9 4-9 4-9-4z" /><path d="M3 7v10l9 4 9-4V7" /></svg>
                </span>
                <span className="dash__rt">
                  <span className="dash__nm">{o.distributor}</span>
                  <span className="dash__rsub">
                    <b>{o.lines.length} {o.lines.length === 1 ? "medicine" : "medicines"}</b> · {o.status === "draft" ? "Draft order — review & send" : "Check & import bill on arrival"}
                  </span>
                </span>
                <span className="dash__rowbtn">{o.status === "draft" ? "Review Draft" : "Check Bill"} &rarr;</span>
              </button>
            ))}
            {orders.length > 12 && (
              <div className="dash__scrollfoot">
                <button type="button" className="btn btn--sm" onClick={() => go("buying")}>View all {orders.length} orders &rarr;</button>
              </div>
            )}
          </div>
        </section>
      </div>

      {err && <div className="dash__err">{err}</div>}
    </div>
  );
}
