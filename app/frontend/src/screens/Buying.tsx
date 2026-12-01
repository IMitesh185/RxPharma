import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import { ArrivedOrders } from "../components/ArrivedOrders";
import { OrderLine } from "../components/OrderLine";
import type { ArrivedOrder, PlacedOrder, SupplierOption, SuppliersView, ToOrderRow, ToOrderView } from "../types";

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);
// Everything the pharmacist sees here is in whole strips, never loose tablets.
const stripsOfUnits = (units: number, pack: number) => Math.max(0, Math.ceil(units / Math.max(pack, 1)));

const CHANNELS: Record<string, string> = { mail: "Mail", delivery: "Delivery guy", whatsapp: "WhatsApp" };
const channelLabel = (c: string) => CHANNELS[c] ?? c;

function packUnit(form: string, packSize: number, count = 2): string {
  const plural = count !== 1;
  if (packSize > 1) return plural ? "strips" : "strip";
  const f = (form || "").toLowerCase();
  if (f.includes("cream") || f.includes("ointment") || f.includes("gel")) return plural ? "tubes" : "tube";
  if (f.includes("syrup") || f.includes("suspension") || f.includes("drops") || f.includes("solution")) return plural ? "bottles" : "bottle";
  if (f.includes("injection")) return plural ? "vials" : "vial";
  if (f.includes("sachet")) return plural ? "sachets" : "sachet";
  return plural ? "packs" : "pack";
}

type Filter = "customer" | "catch" | "fast" | "low";
const FILTERS: Filter[] = ["customer", "catch", "fast", "low"];   // priority order
const FILTER_LABEL: Record<Filter, string> = { customer: "Customer", catch: "Shortbook", fast: "Fast Selling", low: "Low Stock" };

// The distributor + price a medicine will be ordered at — the pharmacist's pick
// from the compare, or its usual (last) supplier by default.
type Choice = { distributor: string; perStripCost: number; mrp: number; schemeText: string };
type Basket = { distributor: string; rows: ToOrderRow[]; total: number };

// Buy & Stock · Buying — "what to buy today?" Left: a ranked list (customer
// orders first, then fast movers, then run-low stock), all in strips, each routed
// to a distributor. Right: the orders forming per distributor. Orders are stored
// when sent and only clear when Receiving logs the goods.
export function Buying() {
  const [data, setData] = useState<ToOrderView | null>(null);
  const [placed, setPlaced] = useState<PlacedOrder[]>([]);
  const [customerRequests, setCustomerRequests] = useState<ArrivedOrder[]>([]);
  const [distContacts, setDistContacts] = useState<Record<string, { email: string; phones: string[] }>>({});
  const [tab, setTab] = useState<"plan" | "orders">("plan");
  const [filter, setFilter] = useState<Filter | null>(null);   // null = show everything
  const [skipped, setSkipped] = useState<Set<string>>(() => new Set());
  const [showSkipped, setShowSkipped] = useState(false);
  const [msg, setMsg] = useState("");
  const [qty, setQty] = useState<Record<string, number>>({});
  const [chosen, setChosen] = useState<Record<string, Choice>>({});
  const [addOpen, setAddOpen] = useState(false);
  const [form, setForm] = useState({ customerName: "", medName: "", qty: 1, neededBy: "", note: "" });
  const [compareMed, setCompareMed] = useState<ToOrderRow | null>(null);
  const [suppliers, setSuppliers] = useState<SuppliersView | null>(null);
  const [cmpQty, setCmpQty] = useState(1);
  const [sendDist, setSendDist] = useState<string | null>(null);
  const [sentPo, setSentPo] = useState<string | null>(null);
  const [selectedDist, setSelectedDist] = useState<string | null>(null);   // stays highlighted after the preview closes
  const [selectedPo, setSelectedPo] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [s, p, reqs] = await Promise.all([
        runQuery<ToOrderView>({ name: "order.getSuggestions", params: {} }),
        runQuery<PlacedOrder[]>({ name: "order.getPlaced", params: {} }),
        runQuery<ArrivedOrder[]>({ name: "custorder.getRequests", params: {} }).catch(() => ({ data: [] as ArrivedOrder[] })),
      ]);
      setData(s.data);
      setPlaced(p.data);
      setCustomerRequests(Array.isArray(reqs.data) ? reqs.data : []);
      runQuery<{ name: string; email?: string; phones?: string[] }[]>({ name: "distributor.getMaster", params: {} })
        .then((m) => {
          const map: Record<string, { email: string; phones: string[] }> = {};
          for (const d of m.data ?? []) map[d.name] = { email: d.email || "", phones: d.phones || [] };
          setDistContacts(map);
        })
        .catch(() => {});
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  useEffect(() => {
    if (!compareMed && !sendDist && !sentPo) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (compareMed) setCompareMed(null);
      else if (sendDist) setSendDist(null);
      else setSentPo(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [compareMed, sendDist, sentPo]);

  // "Shortbook" = a medicine the pharmacist typed or spoke to add to today's list.
  async function addCatch(medId: string, name: string, units = 1) {
    if (!name.trim()) return;
    try {
      await sendCommand({ name: "custorder.place", payload: { medId, medName: name.trim(), qty: units, kind: "catch" }, correlation: newCorrelation() });
      setFilter("catch");
      setMsg(`${name.trim()} added to today's list.`);
      await refresh();
    } catch (e) { setMsg("rejected: " + describe(e)); }
  }

  const rows = data?.rows ?? [];
  const keyOf = (r: ToOrderRow) => r.productId || "name:" + r.name;
  const qtyOf = (r: ToOrderRow) => (skipped.has(keyOf(r)) ? 0 : keyOf(r) in qty ? qty[keyOf(r)] : r.suggestedQty);
  const packOf = (r: ToOrderRow) => Math.max(r.packSize, 1);
  const stripsOf = (r: ToOrderRow) => Math.ceil(qtyOf(r) / packOf(r));
  const setStrips = (r: ToOrderRow, n: number) => {
    const k = keyOf(r);
    setSkipped((prev) => { if (!prev.has(k)) return prev; const next = new Set(prev); next.delete(k); return next; });
    setQty((prev) => ({ ...prev, [k]: Math.max(0, Math.round(n)) * packOf(r) }));
  };
  const toggleSkip = (r: ToOrderRow) => {
    const k = keyOf(r);
    const willSkip = !skipped.has(k);
    setSkipped((prev) => {
      const next = new Set(prev);
      if (next.has(k)) next.delete(k);
      else next.add(k);
      return next;
    });
    if (willSkip && r.suggestedQty > 0) {
      void sendCommand({
        name: "order.recordFeedback",
        payload: {
          medId: r.productId, medName: r.name,
          recommendedQty: r.suggestedQty, decidedQty: 0, action: "skipped", reason: "skipped by pharmacist",
        },
        correlation: newCorrelation(),
      }).catch(() => {});
    }
  };
  const choiceFor = (r: ToOrderRow): Choice =>
    chosen[keyOf(r)] || { distributor: r.distributor, perStripCost: r.purchaseRate, mrp: r.mrp, schemeText: r.schemeText };

  // The filter only narrows what's shown; baskets come from all active quantities.
  const inFilter = (r: ToOrderRow) => {
    if (!showSkipped && skipped.has(keyOf(r))) return false;
    if (!filter) return true;
    if (filter === "low") return r.reasons.includes("low") || r.reasons.includes("out");
    return r.reasons.includes(filter);
  };
  const view = rows.filter(inFilter);
  const skippedCount = rows.filter((r) => skipped.has(keyOf(r))).length;

  const basketMap: Record<string, Basket> = {};
  const baskets: Basket[] = [];
  const noSupplier: ToOrderRow[] = [];
  for (const r of rows) {
    if (qtyOf(r) <= 0) continue;
    const ch = choiceFor(r);
    if (!r.productId || !ch.distributor) { noSupplier.push(r); continue; }
    let b = basketMap[ch.distributor];
    if (!b) { b = basketMap[ch.distributor] = { distributor: ch.distributor, rows: [], total: 0 }; baskets.push(b); }
    b.rows.push(r);
    b.total += stripsOf(r) * ch.perStripCost;
  }
  baskets.sort((a, b) => a.distributor.localeCompare(b.distributor));
  const grandTotal = baskets.reduce((a, b) => a + b.total, 0);

  function category(r: ToOrderRow): string {
    if (r.reasons.includes("customer")) return "customer";
    if (r.reasons.includes("catch")) return "catch";
    if (r.reasons.includes("fast")) return "fast";
    if (r.reasons.includes("low") || r.reasons.includes("out")) return "low";
    return "restock";
  }
  const reqByOrderId = Object.fromEntries(customerRequests.map((req) => [req.orderId, req]));

  function whyCell(r: ToOrderRow) {
    const cat = category(r);
    const s = stripsOfUnits(r.customerQty, r.packSize);
    const u = packUnit(r.form, r.packSize, s);
    const who = r.customerNames[0] || "";
    if (cat === "customer") {
      const linkedReqs = (r.customerOrderIds ?? []).map((id) => reqByOrderId[id]).filter(Boolean);
      const upfrontTotal = linkedReqs.filter((rq) => rq.upfrontPaid).reduce((sum, rq) => sum + (rq.paidAmount ?? 0), 0);
      const floatingReq = linkedReqs.find((rq) => rq.checkFloatingBill);
      const deltaTotal = linkedReqs.reduce((sum, rq) => sum + (rq.mrpDelta ?? 0), 0);
      return (
        <>
          <span className="buy__pill buy__pill--customer">Customer</span>
          <small>
            {who || "General"} &mdash; {s} {u}
            {upfrontTotal > 0 ? ` · Paid ${money(upfrontTotal)}` : ""}
            {floatingReq ? ` · Check floating #${floatingReq.floatingInvoiceNo}` : ""}
            {deltaTotal > 0 ? ` · Owes +${money(deltaTotal)}` : deltaTotal < 0 ? ` · Refund ${money(Math.abs(deltaTotal))}` : ""}
          </small>
        </>
      );
    }
    if (cat === "catch") return <><span className="buy__pill buy__pill--catch">Shortbook</span><small>{who ? `${who} — ${s} ${u}` : `Added at counter · ${s} ${u}`}</small></>;
    if (r.reasons.includes("out")) return <><span className="buy__pill buy__pill--low">Out of stock</span><small>Finished &mdash; reorder</small></>;
    if (cat === "fast") { const w = stripsOfUnits(r.soldWeek, r.packSize); return <><span className="buy__pill buy__pill--fast">Selling fast</span><small>~{w} {packUnit(r.form, r.packSize, w)}/week</small></>; }
    if (cat === "low") { const h = stripsOfUnits(r.onHand, r.packSize); return <><span className="buy__pill buy__pill--low">Low stock</span><small>{h} {packUnit(r.form, r.packSize, h)} left</small></>; }
    return <><span className="buy__pill buy__pill--neutral">Refill</span><small>Recently sold</small></>;
  }

  async function addCustomerOrder() {
    if (!form.medName.trim()) { setMsg("Enter the medicine the customer wants."); return; }
    try {
      await sendCommand({
        name: "custorder.place",
        payload: {
          customerName: form.customerName.trim(), medName: form.medName.trim(),
          qty: Math.max(1, Number(form.qty) || 1), neededBy: form.neededBy, note: form.note.trim(),
        },
        correlation: newCorrelation(),
      });
      setAddOpen(false);
      setForm({ customerName: "", medName: "", qty: 1, neededBy: "", note: "" });
      setMsg("Added to the list.");
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function openCompare(r: ToOrderRow) {
    if (!r.productId) return;
    setCompareMed(r);
    setSuppliers(null);
    setCmpQty(Math.max(1, stripsOf(r)));
    try {
      const res = await runQuery<SuppliersView>({ name: "order.getSuppliers", params: { medId: r.productId } });
      setSuppliers(res.data);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  function chooseSupplier(r: ToOrderRow, s: SupplierOption) {
    setChosen((prev) => ({
      ...prev,
      [keyOf(r)]: { distributor: s.distributor, perStripCost: s.perStripCost, mrp: s.mrp, schemeText: s.schemeText },
    }));
    setStrips(r, Math.max(0, cmpQty));
    setCompareMed(null);
    setSuppliers(null);
    setMsg(`${r.name} \u2192 ${s.distributor}.`);
  }

  async function send(basket: Basket, channel: string) {
    try {
      const lines = basket.rows.map((r) => {
        const ch = choiceFor(r);
        return { medId: r.productId, name: r.name, qty: qtyOf(r), packSize: r.packSize, purchaseRate: ch.perStripCost, mrp: ch.mrp };
      });
      await sendCommand({
        name: "order.placeNow",
        payload: { distributor: basket.distributor, channel, lines },
        correlation: newCorrelation(),
      });
      for (const r of basket.rows) {
        const decided = qtyOf(r);
        if (r.suggestedQty > 0) {
          void sendCommand({
            name: "order.recordFeedback",
            payload: {
              medId: r.productId, medName: r.name,
              recommendedQty: r.suggestedQty, decidedQty: decided,
              action: decided === r.suggestedQty ? "accepted" : "modified",
            },
            correlation: newCorrelation(),
          }).catch(() => {});
        }
        for (const id of r.customerOrderIds) {
          await sendCommand({ name: "custorder.close", payload: { orderId: id, outcome: "ordered" }, correlation: newCorrelation() });
        }
      }
      setQty((prev) => { const n = { ...prev }; for (const r of basket.rows) n[keyOf(r)] = 0; return n; });
      setSendDist(null);
      setMsg(`Order sent to ${basket.distributor} by ${channelLabel(channel)}.`);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  return (
    <div className="buy">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">What to buy today</h1>
          <p className="page-head__sub">Customer promises first, then fast-selling and low-stock medicines.</p>
        </div>
        <div className="page-head__acts">
          <button className="btn btn--primary" onClick={() => setAddOpen((o) => !o)}>+ Customer order</button>
        </div>
      </header>

      <ArrivedOrders version={data} />

      <OrderLine onMessage={setMsg} onAdd={(candidate, units) => addCatch(candidate.productId, candidate.brand, units)} />

      {addOpen && (
        <div className="buy__add">
          <label className="buy__field buy__field--grow">
            <span>Medicine</span>
            <input value={form.medName} onChange={(e) => setForm({ ...form, medName: e.target.value })} placeholder="e.g. Azithral 500mg" autoFocus />
          </label>
          <label className="buy__field">
            <span>Customer <small className="muted">optional</small></span>
            <input value={form.customerName} onChange={(e) => setForm({ ...form, customerName: e.target.value })} placeholder="name" />
          </label>
          <label className="buy__field buy__field--qty">
            <span>Qty</span>
            <input type="number" min={1} value={form.qty} onChange={(e) => setForm({ ...form, qty: Number(e.target.value) })} />
          </label>
          <label className="buy__field">
            <span>Needed by <small className="muted">optional</small></span>
            <input type="date" value={form.neededBy} onChange={(e) => setForm({ ...form, neededBy: e.target.value })} />
          </label>
          <div className="buy__addact">
            <button className="btn btn--sm" onClick={() => setAddOpen(false)}>Cancel</button>
            <button className="btn btn--sm btn--primary" onClick={addCustomerOrder}>Add</button>
          </div>
        </div>
      )}

      <div className="buy__body">
        <div className="buy__toolbar">
          <div className="buy__filters">
            <button className={"buy__filter" + (filter === null ? " on" : "")} onClick={() => setFilter(null)}>All ({rows.length - skippedCount})</button>
            {FILTERS.map((f) => (
              <button key={f} className={"buy__filter buy__filter--" + f + (filter === f ? " on" : "")} onClick={() => setFilter(filter === f ? null : f)}>{FILTER_LABEL[f]}</button>
            ))}
            {skippedCount > 0 && (
              <button className={"buy__filter" + (showSkipped ? " on" : "")} onClick={() => setShowSkipped((s) => !s)}>
                Skipped ({skippedCount})
              </button>
            )}
          </div>
          <div className="buy__tabs">
            <button className={tab === "plan" ? "on" : ""} onClick={() => setTab("plan")}>To buy <span className="buy__count">{rows.length - skippedCount}</span></button>
            <button className={tab === "orders" ? "on" : ""} onClick={() => setTab("orders")}>Orders sent <span className="buy__count">{placed.length}</span></button>
          </div>
        </div>

        {tab === "plan" && (
          <div className="buy__plan">
            <section className="buy__panel">
              <div className="buy__phead"><h3>To order</h3><small>Customer requests first &middot; click a distributor to compare rates</small></div>
              <div className="buy__scroll">
                <table className="buy__plantable">
                  <thead>
                    <tr>
                      <th>Medicine</th><th>Reason</th><th className="center">Stock</th>
                      <th className="center">Order</th><th>Distributor</th><th className="center" aria-label="Skip" />
                    </tr>
                  </thead>
                  <tbody>
                    {view.length === 0 && (
                      <tr><td colSpan={6}><div className="buy__empty">{rows.length === 0 ? "Nothing to buy right now \u2014 you're well stocked." : "Nothing in this filter."}</div></td></tr>
                    )}
                    {view.map((r) => {
                      const ch = choiceFor(r);
                      const usableStrips = stripsOfUnits(r.usableOnHand ?? r.onHand, r.packSize);
                      const reservedStrips = r.reservedUnits ? stripsOfUnits(r.reservedUnits, r.packSize) : 0;
                      const incomingStrips = r.onOrder ? stripsOfUnits(r.onOrder, r.packSize) : 0;
                      const unit = packUnit(r.form, r.packSize, stripsOf(r));
                      const unitOne = packUnit(r.form, r.packSize, 1);
                      const isSkipped = skipped.has(keyOf(r));
                      const highQtyWarn = !isSkipped && stripsOf(r) >= 10 && r.soldWeek === 0 && r.customerQty === 0;
                      return (
                        <tr key={keyOf(r)} className={"buy__row--" + category(r) + (isSkipped ? " buy__row--skipped" : "")}>
                          <td className="buy__med">
                            <b>{r.name}</b>
                            <small>{[r.molecule, r.strength, r.form].filter(Boolean).join(" \u00b7 ") || "New medicine"}</small>
                          </td>
                          <td className="buy__reason" title={r.reasonExplanation || undefined}>
                            {whyCell(r)}
                          </td>
                          <td className="center">
                            {r.productId ? (
                              <div className="buy__stockcell">
                                <b>{usableStrips} {packUnit(r.form, r.packSize, usableStrips)}</b>
                                {r.soldWeek > 0 && <small className="muted">~{stripsOfUnits(r.soldWeek, r.packSize)}/wk</small>}
                                {reservedStrips > 0 && <small className="muted">+{reservedStrips} reserved</small>}
                                {incomingStrips > 0 && <small className="muted">+{incomingStrips} on way</small>}
                              </div>
                            ) : <span className="faint">&mdash;</span>}
                          </td>
                          <td className="center">
                            {r.productId ? (
                              <div className="buy__qtycol">
                                <input
                                  className={"buy__qtyin" + (highQtyWarn ? " buy__qtyin--warn" : "")}
                                  type="number" min={0}
                                  title={highQtyWarn ? "Suggested qty looks high for 0 weekly sales — adjust or skip" : undefined}
                                  value={stripsOf(r)}
                                  onChange={(e) => setStrips(r, Number(e.target.value) || 0)}
                                />
                                <small className="muted">{unit}</small>
                              </div>
                            ) : <span className="faint">&mdash;</span>}
                          </td>
                          <td>
                            {r.productId
                              ? <button className="buy__pick" onClick={() => openCompare(r)}>
                                  <b>{ch.distributor || "Choose"} &#9662;</b>
                                  <small>{ch.schemeText ? ch.schemeText + " \u00b7 " : ""}{money(ch.perStripCost)}/{unitOne}</small>
                                </button>
                              : <span className="muted">Set at Receiving</span>}
                          </td>
                          <td className="center">
                            <button
                              type="button"
                              className="buy__skip"
                              title={isSkipped ? "Include in today's order" : "Skip for today"}
                              aria-label={isSkipped ? `Restore ${r.name}` : `Skip ${r.name}`}
                              onClick={() => toggleSkip(r)}
                            >
                              {isSkipped ? "↩" : "×"}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {noSupplier.length > 0 && (
                <div className="buy__nonefoot">
                  <b>{noSupplier.length} new medicine{noSupplier.length === 1 ? "" : "s"}</b> ({noSupplier.map((r) => r.name).join(", ")}) &mdash; distributor is linked when the first bill arrives at Receiving.
                </div>
              )}
            </section>

            <aside className="buy__panel">
              <div className="buy__phead"><h3>Orders to send</h3><span className="buy__count">{baskets.length}</span></div>
              <div className="buy__scroll">
                {baskets.length === 0 && (
                  <div className="buy__empty">Adjust quantities on the left &mdash; orders group by distributor here.</div>
                )}
                {baskets.map((b) => {
                  const minOrd = data?.distributorMeta?.[b.distributor]?.minOrder ?? b.rows[0]?.distributorMinOrder ?? 0;
                  const terms = data?.distributorMeta?.[b.distributor]?.terms ?? b.rows[0]?.distributorTerms ?? "";
                  const belowMin = minOrd > 0 && b.total < minOrd;
                  return (
                    <button key={b.distributor} className={"buy__basket" + (selectedDist === b.distributor ? " is-active" : "")} onClick={() => { setSelectedDist(b.distributor); setSendDist(b.distributor); }}>
                      <span className="buy__basketid">
                        <b>{b.distributor}</b>
                        <small>
                          {b.rows.length} item{b.rows.length === 1 ? "" : "s"}
                          {terms ? ` · ${terms}` : ""}
                          {belowMin ? ` · below min ${money(minOrd)}` : ""}
                        </small>
                      </span>
                      <span className="buy__money">{money(b.total)}</span>
                      <span className="buy__basketchev">&rsaquo;</span>
                    </button>
                  );
                })}
              </div>
              <div className="buy__basketfoot"><span>Today&rsquo;s draft</span><b>{money(grandTotal)}</b></div>
            </aside>
          </div>
        )}

        {tab === "orders" && (
          <div className="buy__orders">
            <section className="buy__panel">
              <div className="buy__phead"><h3>Orders sent</h3><small>Grouped by distributor &middot; awaiting delivery</small></div>
              <div className="buy__scroll">
                {placed.length === 0 && <div className="buy__empty">No orders sent yet. Send one from the Orders column.</div>}
                {placed.map((o) => (
                  <button key={o.poId} className={"buy__ordercard" + (selectedPo === o.poId ? " is-active" : "")} onClick={() => { setSelectedPo(o.poId); setSentPo(o.poId); }}>
                    <span><b>{o.distributor}</b><small>{o.itemCount} medicine{o.itemCount === 1 ? "" : "s"} &middot; by {channelLabel(o.channel)}</small></span>
                    <span className="buy__money">{money(o.total)}</span>
                    <span className="buy__pill buy__pill--soon">awaiting</span>
                  </button>
                ))}
              </div>
            </section>
            <aside className="buy__panel">
              <div className="buy__phead"><h3>Today</h3></div>
              <div className="buy__summary">
                <div className="buy__snum">{placed.length}</div><div className="buy__slabel">orders sent</div>
                <hr />
                <div className="buy__snum">{placed.reduce((a, o) => a + o.itemCount, 0)}</div><div className="buy__slabel">medicines on the way</div>
              </div>
            </aside>
          </div>
        )}
      </div>

      <div className="buy__status">{msg}</div>

      {compareMed && (
        <div className="buy__modalwrap" onClick={() => setCompareMed(null)}>
          <div className="buy__modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <header className="buy__modalhd">
              <div>
                <b>{compareMed.name}</b>
                <div className="muted">
                  Choose a distributor &middot; quantity in strips
                  {suppliers && (
                    <> &middot; Usable stock: <b>{stripsOfUnits(suppliers.usableOnHand ?? compareMed.onHand, compareMed.packSize)}</b> strips
                    {suppliers.onOrder ? ` · Incoming: ${stripsOfUnits(suppliers.onOrder, compareMed.packSize)} strips` : ""}
                    {suppliers.soldMonth ? ` · 30d sales: ${stripsOfUnits(suppliers.soldMonth, compareMed.packSize)} strips` : ""}</>
                  )}
                </div>
              </div>
              <button className="linklike" onClick={() => setCompareMed(null)}>close</button>
            </header>
            <div className="buy__modalbody">
              {!suppliers ? <div className="buy__empty">Loading&hellip;</div>
                : suppliers.rows.length === 0 ? <div className="buy__empty">No distributor has supplied this yet.</div>
                : (
                  <table className="tbl">
                    <thead><tr>
                      <th>Distributor</th><th>Scheme</th><th className="ta-right">List rate</th><th className="ta-right">Cost on their bills</th>
                      <th className="ta-right">MRP</th><th className="ta-center">Qty</th><th className="ta-right">Total</th><th></th>
                    </tr></thead>
                    <tbody>
                      {suppliers.rows.map((s) => {
                        const cost = s.effectiveCost || s.perStripCost;
                        return (
                          <tr key={s.distributor}>
                            <td>
                              <b>{s.distributor}</b>
                              {(s.terms || s.minOrder) && (
                                <small className="muted" style={{ display: "block" }}>
                                  {[s.terms, s.minOrder ? `Min ₹${(s.minOrder / 100).toFixed(0)}` : ""].filter(Boolean).join(" · ")}
                                </small>
                              )}
                            </td>
                            <td>
                              {s.schemeText ? (
                                <>
                                  <span className="buy__scheme">&#10022; {s.schemeText}</span>
                                  {s.schemeExpiryRisk === "high" && (
                                    <small className="bad" style={{ display: "block" }}>Short-dated offer (exp {s.schemeExp}) — decline risk</small>
                                  )}
                                </>
                              ) : <span className="buy__dash">&mdash;</span>}
                            </td>
                            <td className="ta-right">{money(s.perStripCost)}</td>
                            <td className="ta-right">
                              {s.billNetPerStrip
                                ? <><b>{money(s.billNetPerStrip)}</b><small className="muted" style={{ display: "block" }}>
                                    {s.billFreePacks ? `${s.billFreePacks} free \u00b7 ` : ""}bill of {s.billedOn}{s.billCount > 1 ? ` (${s.billCount} bills)` : ""}</small></>
                                : <span className="buy__dash">&mdash;</span>}
                            </td>
                            <td className="ta-right">{money(s.mrp)}</td>
                            <td className="ta-center">
                              <div className="buy__qty">
                                <button className="buy__step" onClick={() => setCmpQty((q) => Math.max(0, q - 1))} disabled={cmpQty <= 0} aria-label="one less">&minus;</button>
                                <span className="buy__stripn">{cmpQty}</span>
                                <button className="buy__step" onClick={() => setCmpQty((q) => q + 1)} aria-label="one more">+</button>
                              </div>
                            </td>
                            <td className="ta-right">
                              <b>{money(cmpQty * cost)}</b>
                              {s.perStripCost > 0 && s.perStripCost !== cost && (
                                <small className="muted" style={{ display: "block" }}>
                                  Bill payable: ₹{((cmpQty * s.perStripCost) / 100).toFixed(0)}
                                </small>
                              )}
                            </td>
                            <td><button className="btn btn--sm btn--primary" onClick={() => chooseSupplier(compareMed, s)}>Choose</button></td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}
            </div>
          </div>
        </div>
      )}

      {sendDist && (() => {
        const b = baskets.find((x) => x.distributor === sendDist);
        if (!b) return null;
        const minOrd = data?.distributorMeta?.[b.distributor]?.minOrder ?? b.rows[0]?.distributorMinOrder ?? 0;
        const shortfall = Math.max(0, minOrd - b.total);
        const inBasketIds = new Set(b.rows.map((r) => r.productId));
        const topUps = (data?.topUpByDistributor?.[b.distributor] ?? []).filter((c) => !inBasketIds.has(c.productId));
        const maxTopUp = topUps.reduce((s, c) => s + c.lineCost, 0);
        const canReachMin = shortfall <= 0 || (b.total + maxTopUp) >= minOrd;
        return (
          <div className="buy__modalwrap" onClick={() => setSendDist(null)}>
            <div className="buy__modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
              <header className="buy__modalhd">
                <div><b>{b.distributor}</b><div className="muted">{b.rows.length} item{b.rows.length === 1 ? "" : "s"} &middot; review draft, then send</div></div>
                <button className="linklike" onClick={() => setSendDist(null)}>close</button>
              </header>
              <div className="buy__modalbody">
                <table className="tbl">
                  <thead><tr><th>Medicine</th><th className="ta-center">Strips</th><th className="ta-right">Per strip</th><th className="ta-right">Total</th></tr></thead>
                  <tbody>
                    {b.rows.map((r) => {
                      const ch = choiceFor(r); const st = stripsOf(r);
                      return (
                        <tr key={keyOf(r)}>
                          <td>{r.name}</td>
                          <td className="ta-center">{st}</td>
                          <td className="ta-right">{money(ch.perStripCost)}</td>
                          <td className="ta-right"><b>{money(st * ch.perStripCost)}</b></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>

                {shortfall > 0 && (
                  <div style={{ marginTop: "12px", padding: "10px 12px", background: "var(--surface-2, #fdf8ec)", border: "1px solid var(--border, #e6d5a8)", borderRadius: "6px" }}>
                    <div>
                      <b>Below distributor minimum order ({money(minOrd)})</b> &mdash; shortfall of <b>{money(shortfall)}</b>.
                    </div>
                    {topUps.length > 0 ? (
                      <>
                        <div className="muted" style={{ fontSize: "0.85rem", margin: "4px 0 8px" }}>
                          Legitimate replenishment items from {b.distributor} (based on 30-day demand &amp; current stock):
                        </div>
                        {topUps.map((c) => (
                          <div key={c.productId} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", padding: "6px 0", borderTop: "1px solid rgba(0,0,0,0.06)" }}>
                            <div>
                              <b>{c.name}</b> &middot; {c.suggestedStrips} strip{c.suggestedStrips === 1 ? "" : "s"} ({money(c.lineCost)})
                              <div><small className="muted">{c.reason}</small></div>
                            </div>
                            <button
                              className="btn btn--sm"
                              onClick={() => {
                                const existingRow = rows.find((x) => x.productId === c.productId);
                                if (existingRow) {
                                  setStrips(existingRow, c.suggestedStrips);
                                } else {
                                  void addCatch(c.productId, c.name, c.suggestedUnits);
                                }
                              }}
                            >
                              + Add {c.suggestedStrips} strip{c.suggestedStrips === 1 ? "" : "s"}
                            </button>
                          </div>
                        ))}
                      </>
                    ) : null}
                    {!canReachMin && (
                      <div style={{ marginTop: "8px", fontSize: "0.85rem" }}>
                        <b>No sensible additional stock need reaches {money(minOrd)}.</b> We do not add arbitrary products without demand. You can:
                        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginTop: "6px" }}>
                          <button className="btn btn--sm" onClick={() => setSendDist(null)}>Keep draft &amp; wait for more demand</button>
                          {b.rows[0] && (
                            <button className="btn btn--sm" onClick={() => { const r0 = b.rows[0]; setSendDist(null); void openCompare(r0); }}>
                              Compare other suppliers
                            </button>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
              <footer className="buy__modalfoot">
                <span className="buy__modaltot">{b.rows.length} item{b.rows.length === 1 ? "" : "s"} &middot; <b>{money(b.total)}</b></span>
                <div className="buy__sendby">
                  <span className="muted">Send by</span>
                  <button className="btn btn--sm" title={distContacts[b.distributor]?.email || "No email saved"} onClick={() => send(b, "mail")}>
                    Mail{distContacts[b.distributor]?.email ? ` (${distContacts[b.distributor].email})` : ""}
                  </button>
                  <button className="btn btn--sm" onClick={() => send(b, "delivery")}>Delivery guy</button>
                  <button className="btn btn--sm btn--primary" title={distContacts[b.distributor]?.phones?.[0] || "No phone saved"} onClick={() => send(b, "whatsapp")}>
                    WhatsApp{distContacts[b.distributor]?.phones?.[0] ? ` (${distContacts[b.distributor].phones[0]})` : ""}
                  </button>
                </div>
              </footer>
            </div>
          </div>
        );
      })()}

      {sentPo && (() => {
        const o = placed.find((x) => x.poId === sentPo);
        if (!o) return null;
        return (
          <div className="buy__modalwrap" onClick={() => setSentPo(null)}>
            <div className="buy__modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
              <header className="buy__modalhd">
                <div><b>{o.distributor}</b><div className="muted">Sent by {channelLabel(o.channel)} &middot; awaiting delivery</div></div>
                <button className="linklike" onClick={() => setSentPo(null)}>close</button>
              </header>
              <div className="buy__modalbody">
                <table className="tbl">
                  <thead><tr><th>Medicine</th><th className="ta-center">Strips</th><th className="ta-right">Per strip</th><th className="ta-right">Total</th></tr></thead>
                  <tbody>
                    {o.lines.map((l, i) => (
                      <tr key={i}>
                        <td>{l.name || l.medId}</td>
                        <td className="ta-center">{l.strips}</td>
                        <td className="ta-right">{money(l.perStripCost)}</td>
                        <td className="ta-right"><b>{money(l.amount)}</b></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <footer className="buy__modalfoot">
                <span className="buy__modaltot">{o.itemCount} item{o.itemCount === 1 ? "" : "s"} &middot; <b>{money(o.total)}</b></span>
                <span className="muted">Clears when Receiving logs the goods.</span>
              </footer>
            </div>
          </div>
        );
      })()}
    </div>
  );
}
