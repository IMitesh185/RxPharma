import { useCallback, useEffect, useRef, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import { ArrivedOrders } from "../components/ArrivedOrders";
import { OrderLine } from "../components/OrderLine";
import type { MedView, PlacedOrder, ResolveResult, SupplierOption, SuppliersView, ToOrderRow, ToOrderView } from "../types";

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

type Filter = "customer" | "catch" | "fast" | "low";
const FILTERS: Filter[] = ["customer", "catch", "fast", "low"];   // priority order
const FILTER_LABEL: Record<Filter, string> = { customer: "Customer", catch: "Catch", fast: "Fast Selling", low: "Low Stock" };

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
  const [tab, setTab] = useState<"plan" | "orders">("plan");
  const [filter, setFilter] = useState<Filter | null>(null);   // null = show everything
  const [search, setSearch] = useState("");
  const [results, setResults] = useState<ResolveResult | null>(null);
  const [searchOpen, setSearchOpen] = useState(false);
  const searchRef = useRef<HTMLDivElement>(null);
  const debounce = useRef(0);
  const seq = useRef(0);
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
      const [s, p] = await Promise.all([
        runQuery<ToOrderView>({ name: "order.getSuggestions", params: {} }),
        runQuery<PlacedOrder[]>({ name: "order.getPlaced", params: {} }),
      ]);
      setData(s.data);
      setPlaced(p.data);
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

  useEffect(() => {
    if (!searchOpen) return;
    const onDown = (e: MouseEvent) => {
      if (searchRef.current && !searchRef.current.contains(e.target as Node)) setSearchOpen(false);
    };
    window.addEventListener("mousedown", onDown);
    return () => window.removeEventListener("mousedown", onDown);
  }, [searchOpen]);

  const rows = data?.rows ?? [];
  const keyOf = (r: ToOrderRow) => r.productId || "name:" + r.name;
  const qtyOf = (r: ToOrderRow) => (keyOf(r) in qty ? qty[keyOf(r)] : r.suggestedQty);
  const packOf = (r: ToOrderRow) => Math.max(r.packSize, 1);
  const stripsOf = (r: ToOrderRow) => Math.ceil(qtyOf(r) / packOf(r));
  const setStrips = (r: ToOrderRow, n: number) =>
    setQty((prev) => ({ ...prev, [keyOf(r)]: Math.max(0, Math.round(n)) * packOf(r) }));
  const choiceFor = (r: ToOrderRow): Choice =>
    chosen[keyOf(r)] || { distributor: r.distributor, perStripCost: r.purchaseRate, mrp: r.mrp, schemeText: r.schemeText };

  // The filter only narrows what's shown; baskets come from all quantities.
  const inFilter = (r: ToOrderRow) => {
    if (!filter) return true;
    if (filter === "low") return r.reasons.includes("low") || r.reasons.includes("out");
    return r.reasons.includes(filter);
  };
  const view = rows.filter(inFilter);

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
  function whyCell(r: ToOrderRow) {
    const cat = category(r);
    const s = stripsOfUnits(r.customerQty, r.packSize);
    const who = r.customerNames[0] || "";
    if (cat === "customer") return <><span className="buy__pill buy__pill--customer">Customer</span><small>{who || "A customer"} &mdash; {s} strip{s === 1 ? "" : "s"}</small></>;
    if (cat === "catch") return <><span className="buy__pill buy__pill--catch">Catch</span><small>{who ? who + " \u2014 " : "you added \u00b7 "}{s} strip{s === 1 ? "" : "s"}</small></>;
    if (r.reasons.includes("out")) return <><span className="buy__pill buy__pill--low">Out of stock</span><small>finished &mdash; reorder</small></>;
    if (cat === "fast") { const w = stripsOfUnits(r.soldWeek, r.packSize); return <><span className="buy__pill buy__pill--fast">Selling fast</span><small>~{w} strip{w === 1 ? "" : "s"} a week</small></>; }
    if (cat === "low") { const h = stripsOfUnits(r.onHand, r.packSize); return <><span className="buy__pill buy__pill--low">Running low</span><small>{h} strip{h === 1 ? "" : "s"} in hand</small></>; }
    return <><span className="buy__pill buy__pill--neutral">Refill sold stock</span><small>recently sold</small></>;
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

  function onSearch(v: string) {
    setSearch(v);
    setSearchOpen(Boolean(v.trim()));
    window.clearTimeout(debounce.current);
    const s = ++seq.current;
    debounce.current = window.setTimeout(async () => {
      if (!v.trim()) { setResults(null); setSearchOpen(false); return; }
      try {
        const res = await runQuery<ResolveResult>({ name: "search.resolve", params: { q: v } });
        if (s === seq.current) { setResults(res.data); setSearchOpen(true); }
      } catch (e) { setMsg(describe(e)); }
    }, 150);
  }

  // "Catch" = a medicine the pharmacist typed in (e.g. a phone/WhatsApp request)
  // that isn't otherwise on the list. medId blank = a not-yet-catalogued name.
  async function addCatch(medId: string, name: string, units = 1) {
    if (!name.trim()) return;
    try {
      await sendCommand({ name: "custorder.place", payload: { medId, medName: name.trim(), qty: units, kind: "catch" }, correlation: newCorrelation() });
      setSearch(""); setResults(null); setSearchOpen(false); setFilter("catch");
      setMsg(`${name.trim()} added to today's list.`);
      await refresh();
    } catch (e) { setMsg("rejected: " + describe(e)); }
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
      <header className="buy__head">
        <div>
          <h2>What to buy today</h2>
          <p className="muted">Promised medicines first, then likely stock-outs, then recently-sold stock.</p>
        </div>
        <button className="btn btn--sm btn--primary" onClick={() => setAddOpen((o) => !o)}>+ Customer order</button>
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
          <div className="buy__searchwrap" ref={searchRef}>
            <label className="buy__search">
              <span aria-hidden="true">&#9906;</span>
              <input
                value={search}
                onChange={(e) => onSearch(e.target.value)}
                onFocus={() => { if (search.trim()) setSearchOpen(true); }}
                onKeyDown={(e) => { if (e.key === "Escape") setSearchOpen(false); else if (e.key === "Enter" && search.trim() && (!results || results.exact.length === 0)) addCatch("", search); }}
                placeholder="Search a medicine to add"
              />
            </label>
            {searchOpen && results && (
              <div className="buy__results">
                {results.exact.length === 0
                  ? <button className="buy__resultrow buy__resultrow--new" onClick={() => addCatch("", search)}>Add &ldquo;{search.trim()}&rdquo; as a new medicine</button>
                  : results.exact.slice(0, 8).map((m: MedView) => (
                      <button key={m.productId} className="buy__resultrow" onClick={() => addCatch(m.productId, m.brand)}>
                        <span className="buy__resultmed"><b>{m.brand}</b><small>{[m.molecule, m.strength, m.form].filter(Boolean).join(" \u00b7 ")}</small></span>
                        <span className={"buy__instock" + (m.inStock ? "" : " buy__instock--no")}>{m.inStock ? "in stock" : "out"}</span>
                      </button>
                    ))}
              </div>
            )}
          </div>
          <div className="buy__filters">
            {FILTERS.map((f) => (
              <button key={f} className={"buy__filter buy__filter--" + f + (filter === f ? " on" : "")} onClick={() => setFilter(filter === f ? null : f)}>{FILTER_LABEL[f]}</button>
            ))}
          </div>
          <div className="buy__tabs">
            <button className={tab === "plan" ? "on" : ""} onClick={() => setTab("plan")}>To buy <span className="buy__count">{rows.length}</span></button>
            <button className={tab === "orders" ? "on" : ""} onClick={() => setTab("orders")}>Orders sent <span className="buy__count">{placed.length}</span></button>
          </div>
        </div>

        {tab === "plan" && (
          <div className="buy__plan">
            <section className="buy__panel">
              <div className="buy__phead"><h3>Start from the top</h3><small>All quantities are strips</small></div>
              <div className="buy__scroll">
                <table className="buy__plantable">
                  <thead>
                    <tr>
                      <th>Medicine</th><th>Why order</th><th className="center">Sold per week</th>
                      <th className="center">In hand</th><th className="center">Buy</th><th>Distributor</th>
                    </tr>
                  </thead>
                  <tbody>
                    {view.length === 0 && (
                      <tr><td colSpan={6}><div className="buy__empty">{rows.length === 0 ? "Nothing to buy right now \u2014 you're well stocked." : "Nothing in this filter."}</div></td></tr>
                    )}
                    {view.map((r) => {
                      const ch = choiceFor(r);
                      return (
                        <tr key={keyOf(r)} className={"buy__row--" + category(r)}>
                          <td className="buy__med"><b>{r.name}</b><small>{[r.molecule, r.strength, r.form].filter(Boolean).join(" \u00b7 ") || "new medicine"}</small></td>
                          <td className="buy__reason">{whyCell(r)}</td>
                          <td className="center">{r.soldWeek > 0 ? stripsOfUnits(r.soldWeek, r.packSize) : <span className="faint">&mdash;</span>}</td>
                          <td className="center">{r.productId ? stripsOfUnits(r.onHand, r.packSize) : <span className="faint">&mdash;</span>}</td>
                          <td className="center">
                            {r.productId
                              ? <input className="buy__qtyin" type="number" min={0} value={stripsOf(r)} onChange={(e) => setStrips(r, Number(e.target.value) || 0)} />
                              : <span className="faint">&mdash;</span>}
                          </td>
                          <td>
                            {r.productId
                              ? <button className="buy__pick" onClick={() => openCompare(r)}>
                                  <b>{ch.distributor || "Choose"} &#9662;</b>
                                  <small>{ch.schemeText ? ch.schemeText + " \u00b7 " : ""}{money(ch.perStripCost)}/strip</small>
                                </button>
                              : <span className="muted">no supplier yet</span>}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>

            <aside className="buy__panel">
              <div className="buy__phead"><h3>Orders</h3><span className="buy__count">{baskets.length}</span></div>
              <div className="buy__scroll">
                {baskets.length === 0 && noSupplier.length === 0 && (
                  <div className="buy__empty">Set a quantity on the left &mdash; orders gather here by distributor.</div>
                )}
                {baskets.map((b) => (
                  <button key={b.distributor} className={"buy__basket" + (selectedDist === b.distributor ? " is-active" : "")} onClick={() => { setSelectedDist(b.distributor); setSendDist(b.distributor); }}>
                    <span className="buy__basketid">
                      <b>{b.distributor}</b>
                      <small>{b.rows.length} item{b.rows.length === 1 ? "" : "s"}</small>
                    </span>
                    <span className="buy__money">{money(b.total)}</span>
                    <span className="buy__basketchev">&rsaquo;</span>
                  </button>
                ))}
                {noSupplier.length > 0 && (
                  <div className="buy__nonewrap">
                    <div className="buy__nonehd"><b>No distributor yet</b><span className="muted">a supplier is set at Receiving</span></div>
                    <div className="buy__none">{noSupplier.map((r) => <span key={keyOf(r)} className="buy__nonepill">{r.name} &middot; {stripsOf(r)} strips</span>)}</div>
                  </div>
                )}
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
              <div><b>{compareMed.name}</b><div className="muted">Choose a distributor &middot; quantity in strips</div></div>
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
                            <td><b>{s.distributor}</b></td>
                            <td>{s.schemeText ? <span className="buy__scheme">&#10022; {s.schemeText}</span> : <span className="buy__dash">&mdash;</span>}</td>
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
                            <td className="ta-right"><b>{money(cmpQty * cost)}</b></td>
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
        return (
          <div className="buy__modalwrap" onClick={() => setSendDist(null)}>
            <div className="buy__modal" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
              <header className="buy__modalhd">
                <div><b>{b.distributor}</b><div className="muted">{b.rows.length} item{b.rows.length === 1 ? "" : "s"} &middot; review, then send</div></div>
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
              </div>
              <footer className="buy__modalfoot">
                <span className="buy__modaltot">{b.rows.length} item{b.rows.length === 1 ? "" : "s"} &middot; <b>{money(b.total)}</b></span>
                <div className="buy__sendby">
                  <span className="muted">Send by</span>
                  <button className="btn btn--sm" onClick={() => send(b, "mail")}>Mail</button>
                  <button className="btn btn--sm" onClick={() => send(b, "delivery")}>Delivery guy</button>
                  <button className="btn btn--sm btn--primary" onClick={() => send(b, "whatsapp")}>WhatsApp</button>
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
