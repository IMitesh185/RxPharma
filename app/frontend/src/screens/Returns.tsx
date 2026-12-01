import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { ExpiringBatchView, InvoiceView, ReturnView, ReturnableBillLine, ReturnableBillSummary } from "../types";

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

function qtyText(qty: number, packSize = 1): string {
  const pack = Math.max(packSize || 1, 1);
  if (pack <= 1) return `${qty} unit${qty === 1 ? "" : "s"}`;
  const strips = Math.floor(qty / pack);
  const loose = qty % pack;
  if (strips > 0 && loose > 0) return `${strips} strip${strips === 1 ? "" : "s"} + ${loose} tab`;
  if (strips > 0) return `${strips} strip${strips === 1 ? "" : "s"} (${qty})`;
  return `${loose} tab${loose === 1 ? "" : "s"}`;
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
  const initialSearch = (() => {
    const hash = window.location.hash || "";
    const idx = hash.indexOf("?");
    if (idx < 0) return "";
    return new URLSearchParams(hash.slice(idx + 1)).get("q") || "";
  })();
  const [section, setSection] = useState<"customer" | "distributor">(initialSearch ? "customer" : "customer");
  const [custQuery, setCustQuery] = useState(initialSearch);
  const [custBills, setCustBills] = useState<ReturnableBillSummary[]>([]);
  const [selectedBill, setSelectedBill] = useState<ReturnableBillSummary | null>(null);
  const [selectedLine, setSelectedLine] = useState<ReturnableBillLine | null>(null);
  const [retQty, setRetQty] = useState("1");
  const [retUnit, setRetUnit] = useState<"tab" | "strip" | "unit">("tab");
  const [retReason, setRetReason] = useState("");
  const [restock, setRestock] = useState(true);
  const [overrideCaution, setOverrideCaution] = useState(false);
  const [lots, setLots] = useState<ExpiringBatchView[]>([]);
  const [returns, setReturns] = useState<ReturnView[]>([]);
  const [credit, setCredit] = useState<Record<string, string>>({});
  const [groupByDist, setGroupByDist] = useState(true);
  const [filterFate, setFilterFate] = useState<"all" | "return" | "dispose" | "sell">("all");
  const [billView, setBillView] = useState<InvoiceView | null>(null);
  const [msg, setMsg] = useState("");

  const loadCustomerBills = useCallback(async (q: string) => {
    try {
      const r = await runQuery<ReturnableBillSummary[]>({ name: "sale.listReturnableBills", params: { q } });
      const list = Array.isArray(r.data) ? r.data : [];
      setCustBills(list);
      if (list.length > 0 && (!selectedBill || !list.some((b) => b.saleId === selectedBill.saleId))) {
        setSelectedBill(list[0]);
        const firstLine = list[0].lines.find((l) => l.remainingBaseQty > 0) ?? list[0].lines[0] ?? null;
        setSelectedLine(firstLine);
        if (firstLine) {
          setRetUnit(firstLine.packSize > 1 ? "tab" : "unit");
          setRetQty("1");
        }
      }
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, [selectedBill]);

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
    void refresh();
    void loadCustomerBills(custQuery);
  }, [refresh]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const t = window.setTimeout(() => { void loadCustomerBills(custQuery); }, 180);
    return () => window.clearTimeout(t);
  }, [custQuery]); // eslint-disable-line react-hooks/exhaustive-deps

  async function checkLineReturnability(bill: ReturnableBillSummary, line: ReturnableBillLine, qtyRaw: string, unit: "tab" | "strip" | "unit") {
    const q = Math.max(1, Number(qtyRaw) || 1);
    try {
      const r = await runQuery<{ bill: ReturnableBillSummary; line: ReturnableBillLine } | null>({
        name: "sale.checkReturnability",
        params: { saleId: bill.saleId, lineId: line.lineId, qty: q, unit },
      });
      if (r.data?.line) {
        setSelectedLine(r.data.line);
        setSelectedBill(r.data.bill);
      }
    } catch { /* ignore */ }
  }

  async function submitCustomerReturn() {
    if (!selectedBill || !selectedLine) return;
    const qty = Math.max(1, Math.round(Number(retQty) || 0));
    try {
      const r = await sendCommand({
        name: "sale.returnLine",
        payload: {
          saleId: selectedBill.saleId,
          lineId: selectedLine.lineId,
          qty,
          unit: retUnit,
          reason: retReason.trim(),
          restock,
          overrideCaution,
        },
        correlation: newCorrelation(),
      });
      const res = r.result as { refundAmount?: number; restocked?: boolean; udharCredited?: number };
      setMsg(
        `Returned ${qty} ${retUnit}(s) of ${selectedLine.medName} · Refund ${money(Number(res.refundAmount || 0))}`
        + (res.udharCredited ? ` (credited ${money(res.udharCredited)} to Udhaar)` : "")
        + (res.restocked ? " · Added back to shelf stock" : " · Not restocked")
      );
      setOverrideCaution(false);
      setRetReason("");
      await loadCustomerBills(custQuery);
      const updated = await runQuery<{ bill: ReturnableBillSummary; line: ReturnableBillLine } | null>({
        name: "sale.checkReturnability",
        params: { saleId: selectedBill.saleId, lineId: selectedLine.lineId },
      });
      if (updated.data) {
        setSelectedBill(updated.data.bill);
        setSelectedLine(updated.data.line);
      }
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function run(name: string, payload: Record<string, unknown>, ok: string) {
    try {
      await sendCommand({ name, payload, correlation: newCorrelation() });
      setMsg(ok);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function prepareGroup(batches: ExpiringBatchView[], distributor: string) {
    const eligible = batches.filter((b) => fate(b) === "return" && b.qty > 0 && !b.returnStatus);
    if (eligible.length === 0) return;
    try {
      for (const b of eligible) {
        await sendCommand({ name: "inventory.prepareReturn", payload: { batchId: b.batchId }, correlation: newCorrelation() });
      }
      setMsg(`Prepared ${eligible.length} return item${eligible.length === 1 ? "" : "s"} for ${distributor || "distributor"}.`);
      await refresh();
    } catch (e) {
      setMsg("rejected: " + describe(e));
      await refresh();
    }
  }

  async function openSourceBill(invoiceId?: string) {
    if (!invoiceId) return;
    try {
      const res = await runQuery<InvoiceView | null>({ name: "receiving.getInvoice", params: { id: invoiceId } });
      if (res.data) setBillView(res.data);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  const activeLots = lots.filter((b) => b.qty > 0 || b.returnStatus);
  const filteredLots = activeLots.filter((b) => filterFate === "all" || fate(b) === filterFate);
  const returnEligible = activeLots.filter((b) => fate(b) === "return" && b.qty > 0 && !b.returnStatus);
  const totalAcqAtRisk = returnEligible.reduce((s, b) => s + (b.acquisitionValue ?? 0), 0);

  const groupedLots: { distributor: string; items: ExpiringBatchView[] }[] = [];
  if (groupByDist) {
    const map = new Map<string, ExpiringBatchView[]>();
    for (const b of filteredLots) {
      const d = b.distributor || "Unlinked / Opening stock";
      if (!map.has(d)) map.set(d, []);
      map.get(d)!.push(b);
    }
    for (const [distributor, items] of map.entries()) {
      groupedLots.push({ distributor, items });
    }
  } else {
    groupedLots.push({ distributor: "All medicines", items: filteredLots });
  }

  return (
    <div className="ret">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Returns</h1>
          <p className="page-head__sub">Take back customer medicines or return near-expiry stock to distributors.</p>
        </div>
        <div className="seg-tabs" role="tablist" aria-label="Return type">
          <button
            type="button"
            role="tab"
            aria-selected={section === "customer"}
            className={"seg-tab" + (section === "customer" ? " is-active" : "")}
            onClick={() => setSection("customer")}
          >
            Customer Returns
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={section === "distributor"}
            className={"seg-tab" + (section === "distributor" ? " is-active" : "")}
            onClick={() => setSection("distributor")}
          >
            Expiry / Distributor
          </button>
        </div>
      </header>

      {section === "customer" ? (
        <div className="rx-singlepane">
          <section className="pane" style={{ display: "grid", gap: "0.75rem" }}>
            <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
              <input
                className="cmp__filter"
                style={{ flex: 1, minWidth: "240px" }}
                placeholder="Search customer name (e.g. Kiara), bill no, or medicine..."
                value={custQuery}
                onChange={(e) => {
                  setCustQuery(e.target.value);
                  setSelectedBill(null);
                  setSelectedLine(null);
                }}
              />
              {selectedBill && (
                <button
                  type="button"
                  className="btn btn--sm"
                  onClick={() => {
                    setSelectedBill(null);
                    setSelectedLine(null);
                  }}
                >
                  All matching bills ({custBills.length})
                </button>
              )}
            </div>

            {!selectedBill ? (
              <table className="tbl" style={{ marginTop: 0 }}>
                <thead>
                  <tr><th>Bill &amp; Date</th><th>Customer</th><th>Medicines</th><th className="ta-right">Bill Total</th><th></th></tr>
                </thead>
                <tbody>
                  {custBills.map((b) => (
                    <tr key={b.saleId}>
                      <td>
                        <b>{b.billNo}</b>
                        <div className="muted" style={{ fontSize: "0.8rem" }}>{b.issuedAt.slice(0, 10)}</div>
                      </td>
                      <td>
                        <b>{b.customerName}</b>
                        {b.buyerName && b.buyerName !== b.customerName && (
                          <div className="muted" style={{ fontSize: "0.8rem" }}>Collected by {b.buyerName}</div>
                        )}
                      </td>
                      <td>{b.lines.map((l) => `${l.medName} (${l.soldQty} ${l.soldUnit})`).join(", ")}</td>
                      <td className="ta-right"><b>{money(b.total)}</b></td>
                      <td className="ta-right">
                        <button
                          type="button"
                          className="btn btn--sm btn--primary"
                          onClick={() => {
                            setSelectedBill(b);
                            const first = b.lines.find((l) => l.remainingBaseQty > 0) ?? b.lines[0] ?? null;
                            setSelectedLine(first);
                            setOverrideCaution(false);
                            if (first) {
                              const u = first.packSize > 1 ? "tab" : "unit";
                              setRetUnit(u);
                              setRetQty("1");
                              void checkLineReturnability(b, first, "1", u);
                            }
                          }}
                        >
                          Open Bill
                        </button>
                      </td>
                    </tr>
                  ))}
                  {custBills.length === 0 && (
                    <tr><td colSpan={5} className="muted">No matching bills found.</td></tr>
                  )}
                </tbody>
              </table>
            ) : (
              <>
                <div className="day__summarybar">
                  <div>
                    <b>Bill {selectedBill.billNo}</b> · {selectedBill.customerName}
                    <span className="muted"> · {selectedBill.issuedAt.slice(0, 10)} · {selectedBill.method === "udhar" ? "Udhaar" : "Paid"}</span>
                  </div>
                  <b>Total {money(selectedBill.total)}</b>
                </div>

                <table className="tbl" style={{ marginTop: 0 }}>
                  <thead>
                    <tr><th>Medicine &amp; Batch</th><th>Sold</th><th>Left to Return</th><th>Loose Tablet History</th><th className="ta-right">Action</th></tr>
                  </thead>
                  <tbody>
                    {selectedBill.lines.map((ln) => (
                      <tr
                        key={ln.lineId}
                        style={{ background: selectedLine?.lineId === ln.lineId ? "var(--brand-weak)" : undefined }}
                      >
                        <td>
                          <b>{ln.medName}</b>
                          <span className="mono muted" style={{ marginLeft: "8px", fontSize: "0.8rem" }}>{ln.batchNo || "—"}</span>
                        </td>
                        <td>{ln.soldQty} {ln.soldUnit}</td>
                        <td><b>{ln.remainingBaseQty}</b> {ln.packSize > 1 ? "tabs" : "units"}</td>
                        <td>
                          {ln.packSize > 1 ? (
                            ln.looseDemandCount > 0
                              ? <span className="ok">Sold in loose {ln.looseDemandCount} time(s) before</span>
                              : <span className="muted">Never sold in loose yet</span>
                          ) : (
                            <span className="muted">Sealed whole pack</span>
                          )}
                        </td>
                        <td className="ta-right">
                          {ln.remainingBaseQty <= 0 ? (
                            <span className="pill pill--sent">All returned</span>
                          ) : (
                            <button
                              type="button"
                              className={"btn btn--sm " + (selectedLine?.lineId === ln.lineId ? "btn--primary" : "")}
                              onClick={() => {
                                setSelectedLine(ln);
                                setOverrideCaution(false);
                                const u = ln.packSize > 1 ? "tab" : "unit";
                                setRetUnit(u);
                                setRetQty("1");
                                void checkLineReturnability(selectedBill, ln, "1", u);
                              }}
                            >
                              {selectedLine?.lineId === ln.lineId ? "Selected" : "Return"}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                {selectedLine && selectedLine.remainingBaseQty > 0 && (
                  <div style={{ display: "grid", gap: "0.75rem", padding: "0.9rem 1rem", background: "var(--surface-2)", border: "1px solid var(--line-2)", borderRadius: "8px" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
                      <b>Returning: {selectedLine.medName}</b>
                      <span>
                        Refund amount:{" "}
                        <b style={{ fontSize: "1.05rem", color: "var(--brand-2)" }}>
                          {money(
                            selectedLine.soldBaseQty > 0
                              ? Math.round(
                                  selectedLine.netAmount
                                    * Math.min(
                                      selectedLine.remainingBaseQty,
                                      (Number(retQty) || 0) * (retUnit === "strip" ? selectedLine.packSize : 1)
                                    )
                                    / selectedLine.soldBaseQty
                                )
                              : 0
                          )}
                        </b>
                      </span>
                    </div>

                    <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
                      <label style={{ display: "inline-flex", gap: "0.45rem", alignItems: "center" }}>
                        Quantity:
                        <input
                          type="number"
                          min={1}
                          max={Math.max(1, selectedLine.remainingBaseQty)}
                          style={{ width: "5rem" }}
                          value={retQty}
                          onChange={(e) => {
                            setRetQty(e.target.value);
                            void checkLineReturnability(selectedBill, selectedLine, e.target.value, retUnit);
                          }}
                        />
                      </label>
                      {selectedLine.packSize > 1 && (
                        <select
                          style={{ minHeight: "2.15rem", padding: "0.25rem 0.5rem" }}
                          value={retUnit}
                          onChange={(e) => {
                            const u = e.target.value as "tab" | "strip" | "unit";
                            setRetUnit(u);
                            void checkLineReturnability(selectedBill, selectedLine, retQty, u);
                          }}
                        >
                          <option value="tab">Tablets (loose)</option>
                          <option value="strip">Strips ({selectedLine.packSize} tabs)</option>
                        </select>
                      )}
                      <label style={{ display: "inline-flex", gap: "0.4rem", alignItems: "center", marginLeft: "auto" }}>
                        <input type="checkbox" checked={restock} onChange={(e) => setRestock(e.target.checked)} />
                        Put back on shelf
                      </label>
                    </div>

                    <div className={"ret__banner " + (selectedLine.returnabilityStatus === "returnable" ? "ret__banner--ok" : "ret__banner--warn")}>
                      <b>{selectedLine.returnabilityStatus === "returnable" ? "Can take back: " : "Check before taking back: "}</b>
                      {selectedLine.returnabilityReason}
                    </div>

                    {selectedLine.returnabilityStatus !== "returnable" && (
                      <label style={{ display: "inline-flex", gap: "0.45rem", alignItems: "center" }}>
                        <input type="checkbox" checked={overrideCaution} onChange={(e) => setOverrideCaution(e.target.checked)} />
                        I checked the strip/pack — it is clean and safe to accept
                      </label>
                    )}

                    <div style={{ display: "flex", gap: "0.65rem", alignItems: "center", flexWrap: "wrap" }}>
                      <input
                        className="cmp__filter"
                        style={{ flex: 1, minWidth: "200px" }}
                        placeholder="Note (optional, e.g. extra tablets / doctor changed medicine)"
                        value={retReason}
                        onChange={(e) => setRetReason(e.target.value)}
                      />
                      <button
                        type="button"
                        className="btn btn--primary"
                        disabled={selectedLine.returnabilityStatus !== "returnable" && !overrideCaution}
                        onClick={() => void submitCustomerReturn()}
                      >
                        Confirm Return &amp; Refund
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}
            {msg && <span className="status">{msg}</span>}
          </section>
        </div>
      ) : (
      <div className="ret__grid">
        <section className="pane">
          <h3>Expiry returns &amp; stock near expiry</h3>
          <div className="ret__toolbar">
            <div className="ret__filters">
              {(["all", "return", "dispose", "sell"] as const).map((k) => (
                <button
                  key={k}
                  className={"btn btn--sm " + (filterFate === k ? "btn--primary" : "btn--ghost")}
                  onClick={() => setFilterFate(k)}
                >
                  {k === "all" ? "All" : k === "return" ? "Return now (≤90d)" : k === "dispose" ? "Expired (dispose)" : "Keep selling (>90d)"}
                </button>
              ))}
              <label className="ret__groupcheck">
                <input type="checkbox" checked={groupByDist} onChange={(e) => setGroupByDist(e.target.checked)} />
                Group by distributor
              </label>
            </div>
          </div>

          {returnEligible.length > 0 && (
            <div className="ret__eligible">
              <span>
                <b>{returnEligible.length} batch{returnEligible.length === 1 ? "" : "es"}</b> eligible to return now
                {totalAcqAtRisk > 0 ? <> &middot; Purchase value <b>{money(totalAcqAtRisk)}</b></> : null}
              </span>
              <button className="btn btn--sm btn--primary" onClick={() => prepareGroup(returnEligible, "all distributors")}>
                Prepare all {returnEligible.length} eligible return{returnEligible.length === 1 ? "" : "s"}
              </button>
            </div>
          )}

          {groupedLots.map((g) => {
            const groupReturnable = g.items.filter((b) => fate(b) === "return" && b.qty > 0 && !b.returnStatus);
            const groupAcq = g.items.reduce((s, b) => s + (b.acquisitionValue ?? 0), 0);
            return (
              <div key={g.distributor} className="ret__group">
                {groupByDist && (
                  <div className="ret__grouphd">
                    <div>
                      <b>{g.distributor}</b>
                      <span className="muted"> &middot; {g.items.length} batch{g.items.length === 1 ? "" : "es"}</span>
                      {groupAcq > 0 && <span className="muted"> &middot; purchase value {money(groupAcq)}</span>}
                      {g.items[0]?.returnPolicy && <span className="muted"> &middot; terms: {g.items[0].returnPolicy}</span>}
                    </div>
                    {groupReturnable.length > 1 && (
                      <button className="btn btn--sm btn--primary" onClick={() => prepareGroup(groupReturnable, g.distributor)}>
                        Prepare {groupReturnable.length} for {g.distributor}
                      </button>
                    )}
                  </div>
                )}

                <table className="tbl ret__lots">
                  <thead>
                    <tr>
                      <th>Medicine &amp; Batch</th>
                      <th>Source Bill &amp; Supplier</th>
                      <th>Expires</th>
                      <th className="ta-right">Qty</th>
                      <th className="ta-right">Purchase Value &amp; Recovery</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {g.items.map((b) => {
                      const f = fate(b);
                      const d = daysToExp(b.exp);
                      return (
                        <tr key={b.batchId}>
                          <td>
                            <b>{b.brand || b.productId}</b>
                            {b.strength ? <span className="muted"> {b.strength}</span> : null}
                            <div><span className="mono">{b.batchNo}</span></div>
                          </td>
                          <td>
                            {b.distributor ? <b>{b.distributor}</b> : <span className="muted">Opening stock</span>}
                            {b.invoiceNo ? (
                              <div>
                                <button className="linklike" onClick={() => openSourceBill(b.sourceInvoiceId)}>
                                  Bill {b.invoiceNo}
                                </button>
                                {b.invoiceDate ? <small className="muted"> &middot; {b.invoiceDate}</small> : null}
                              </div>
                            ) : null}
                          </td>
                          <td>
                            <div>{b.exp} <span className="muted">({d < 0 ? "expired" : d + "d left"})</span></div>
                            {f !== "dispose" && b.returnDeadline && (
                              <small className="muted">Return window from {b.returnDeadline}</small>
                            )}
                          </td>
                          <td className="ta-right">{qtyText(b.qty, b.packSize)}</td>
                          <td className="ta-right">
                            {b.acquisitionValue ? (
                              <>
                                <div><b>{money(b.acquisitionValue)}</b></div>
                                <small className="muted">rate {money(b.purchaseRate ?? 0)}/pack</small>
                                {b.estimatedRecovery != null ? (
                                  <div><small className="ok">est. recovery {money(b.estimatedRecovery)} ({((b.recoveryBps ?? 0) / 100).toFixed(0)}%)</small></div>
                                ) : (
                                  <div><small className="muted">recovery per policy</small></div>
                                )}
                              </>
                            ) : (
                              <span className="muted">&mdash;</span>
                            )}
                          </td>
                          <td>
                            <span className={"pill pill--" + b.status}>{b.status.replace("_", "-")}</span>
                            {" "}
                            <span className={"fate fate--" + f}>{f}</span>
                            {b.returnStatus && (
                              <div><small className="ok">return {b.returnStatus}</small></div>
                            )}
                          </td>
                          <td className="ta-right">
                            {b.returnStatus ? (
                              <span className="muted">In return list ({b.returnStatus})</span>
                            ) : f === "return" && b.qty > 0 ? (
                              <button className="btn btn--sm btn--primary" onClick={() => run("inventory.prepareReturn", { batchId: b.batchId }, "return prepared \u2014 ready to dispatch")}>
                                Return
                              </button>
                            ) : f === "dispose" && b.qty > 0 ? (
                              <button className="btn btn--sm btn--danger" onClick={() => run("inventory.dispose", { batchId: b.batchId, reason: "expired" }, "disposed \u2014 removed from saleable stock")}>
                                Dispose
                              </button>
                            ) : (
                              <span className="muted">keep selling</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                    {g.items.length === 0 && <tr><td colSpan={7} className="muted">No lots in this view.</td></tr>}
                  </tbody>
                </table>
              </div>
            );
          })}
          <span className="status">{msg}</span>
        </section>

        <section className="pane">
          <h3>Return claims &amp; credit notes</h3>
          <span className="muted">Prepare &rarr; hand over to distributor &rarr; record confirmed credit note &rarr; apply to distributor bill.</span>

          <div className="ret__cons">
            {returns.length === 0 && <span className="muted">No returns in flight.</span>}
            {returns.map((r) => {
              const suggestedCredit = credit[r.returnId] !== undefined
                ? credit[r.returnId]
                : r.estimatedRecovery != null
                  ? (r.estimatedRecovery / 100).toFixed(2)
                  : r.acquisitionValue
                    ? (r.acquisitionValue / 100).toFixed(2)
                    : "";
              return (
                <div key={r.returnId} className={"ret__con ret__con--" + r.status}>
                  <div className="ret__conhead">
                    <div>
                      <b>{r.brand || "Medicine"}</b>
                      {r.batchNo ? <span className="mono"> &middot; {r.batchNo}</span> : <span className="mono"> &middot; {r.batchId.slice(0, 10)}&hellip;</span>}
                    </div>
                    <span className={"pill pill--" + r.status}>
                      {r.status === "prepared" ? "Return prepared" : r.status === "dispatched" ? "Handed to distributor" : "Credit accepted"}
                    </span>
                  </div>
                  <div className="ret__conmeta">
                    <span><b>{r.distributor || "unknown distributor"}</b></span>
                    {r.invoiceNo && (
                      <button className="linklike" onClick={() => openSourceBill(r.sourceInvoiceId)}>
                        Bill {r.invoiceNo}{r.invoiceDate ? ` (${r.invoiceDate})` : ""}
                      </button>
                    )}
                    <span className="muted">qty {qtyText(r.qty, r.packSize)}</span>
                    {r.exp && <span className="muted">exp {r.exp}</span>}
                    {r.acquisitionValue ? <span className="muted">cost {money(r.acquisitionValue)}</span> : null}
                    {r.estimatedRecovery != null && <span className="muted">est. recovery {money(r.estimatedRecovery)}</span>}
                    {r.credit > 0 && <span className="ok">credit {money(r.credit)}</span>}
                  </div>
                  {r.status === "prepared" && (
                    <div style={{ display: "flex", gap: "8px", alignItems: "center", marginTop: "6px" }}>
                      <button className="btn btn--sm btn--primary" onClick={() => run("inventory.dispatchReturn", { returnId: r.returnId }, "dispatched to distributor")}>
                        Dispatch to distributor
                      </button>
                      <small className="muted">Payable balance is not reduced until credit is confirmed.</small>
                    </div>
                  )}
                  {r.status === "dispatched" && (
                    <div className="ret__accept">
                      <label>
                        Confirmed credit (&#8377;)
                        <input
                          type="number"
                          step="0.01"
                          value={suggestedCredit}
                          placeholder="0"
                          onChange={(e) => setCredit({ ...credit, [r.returnId]: e.target.value })}
                        />
                      </label>
                      <button
                        className="btn btn--sm btn--primary"
                        onClick={() => run("return.accept", { returnId: r.returnId, credit: Math.round(Number(suggestedCredit || 0) * 100) }, "credit accepted \u2014 posted to Distributor Credit")}
                      >
                        Accept credit
                      </button>
                    </div>
                  )}
                  {r.status === "accepted" && (
                    <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap", marginTop: "4px" }}>
                      <span className="ok">&#10003; credited {money(r.credit)}</span>
                      {r.creditNoteStatus === "received" && (
                        <button
                          className="btn btn--sm btn--primary"
                          onClick={() => run("payments.applyCreditNote", { cnId: r.returnId }, `Applied ${money(r.credit)} credit note to ${r.distributor} payable balance.`)}
                        >
                          Apply credit to supplier balance
                        </button>
                      )}
                      {r.creditNoteStatus === "applied" && (
                        <span className="muted">(Applied to {r.distributor} balance)</span>
                      )}
                      <button className="linklike" onClick={() => { location.hash = "#/distributors"; }}>
                        Open Distributor Account &rarr;
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      </div>
      )}

      {billView && (
        <>
          <div className="dist__overlay" onClick={() => setBillView(null)} />
          <aside className="drawer drawer--wide" role="dialog" aria-label="Source purchase bill">
            <div className="drawer__head">
              <div>
                <b>Purchase bill {billView.invoiceNo}</b>
                <div className="muted">{billView.distributor} &middot; {billView.date}</div>
              </div>
              <button className="btn btn--sm btn--ghost" onClick={() => setBillView(null)}>Close</button>
            </div>
            <div className="drawer__body">
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Medicine</th>
                    <th>Batch</th>
                    <th>Expiry</th>
                    <th className="ta-right">Rate</th>
                    <th className="ta-right">MRP</th>
                    <th className="ta-right">Qty</th>
                  </tr>
                </thead>
                <tbody>
                  {billView.lines.map((l) => (
                    <tr key={l.lineId}>
                      <td><b>{l.medName || l.medId}</b></td>
                      <td className="mono">{l.batchNo}</td>
                      <td>{l.exp}</td>
                      <td className="ta-right">{money(l.rate)}</td>
                      <td className="ta-right">{money(l.mrp)}</td>
                      <td className="ta-right">{l.orderedQty}{l.freeQty ? ` + ${l.freeQty} free` : ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </aside>
        </>
      )}
    </div>
  );
}

