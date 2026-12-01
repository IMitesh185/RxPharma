import { Fragment, useCallback, useEffect, useState } from "react";
import { newCorrelation, prescriptionPhotoUrl, runQuery, sendCommand, type Rejection } from "../ipc";
import { describeRxItem } from "../components/PrescriptionPanel";
import { NamesToConfirm } from "../components/NamesToConfirm";
import type {
  LedgerEvidence, LedgerRow, OfferHistoryRow, PrescriptionView, ProvisionalView, RxLedgerEntry, SaleReturnEvidence, SalesAtRiskView, VoiceMetrics,
} from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);
const bps = (value: number | null) => (value === null ? "\u2014" : (value / 100).toFixed(1) + "%");

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return r.message || r.code;
  }
  return String(e);
}

type Tab = "batches" | "offers" | "names" | "provisional" | "customer" | "prescriptions" | "voice";

const TABS: { id: Tab; label: string }[] = [
  { id: "batches", label: "Batches" },
  { id: "offers", label: "Distributor offers" },
  { id: "names", label: "New names on bills" },
  { id: "provisional", label: "Sold before checking" },
  { id: "customer", label: "Customer brings back" },
  { id: "prescriptions", label: "Prescriptions" },
  { id: "voice", label: "Voice accuracy" },
];

const CONCERN: Record<string, string> = {
  not_received: "nothing of this arrived - needs a count",
  returned: "being returned",
  hold: "on hold with the distributor",
};

/**
 * The shop's own records laid side by side: where each batch came from and went, what
 * each distributor charged, medicines seen on bills that the catalogue lacks, goods sold
 * before they were checked, and what the records say about something a customer returns.
 * Every panel shows evidence; none of them decides anything.
 */
export function Trail() {
  const [tab, setTab] = useState<Tab>("batches");
  return (
    <section className="trail">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Stock trail</h1>
          <p className="page-head__sub">Trace batch provenance, distributor prices, unconfirmed names, and prescriptions.</p>
        </div>
      </header>
      <div className="trail__tabs" role="tablist" aria-label="Stock trail">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} className={"seg-tab" + (tab === t.id ? " is-active" : "")}
            onClick={() => setTab(t.id)}>{t.label}</button>
        ))}
      </div>
      <div className="trail__body">
        {tab === "batches" && <Batches />}
        {tab === "offers" && <Offers />}
        {tab === "names" && <Names />}
        {tab === "provisional" && <Provisional />}
        {tab === "customer" && <CustomerReturn />}
        {tab === "prescriptions" && <Prescriptions />}
        {tab === "voice" && <Voice />}
      </div>
    </section>
  );
}

function useQuery<T>(name: string, params: Record<string, unknown>, initial: T): [T, string, boolean] {
  const [data, setData] = useState<T>(initial);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);
  const key = JSON.stringify(params);
  useEffect(() => {
    let live = true;
    runQuery<T>({ name, params: JSON.parse(key) })
      .then((r) => { if (live) { setData(r.data); setError(""); setLoaded(true); } })
      .catch((e) => { if (live) { setError(describe(e)); setLoaded(true); } });
    return () => { live = false; };
  }, [name, key]);
  return [data, error, loaded];
}

function Batches() {
  const [rows, error, loaded] = useQuery<LedgerRow[]>("ledger.getBatchLedger", { onlyOnHand: true }, []);
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState<LedgerRow | null>(null);
  const shown = rows.filter((r) => !filter.trim() || `${r.brand} ${r.batchNo}`.toLowerCase().includes(filter.trim().toLowerCase()));
  return (
    <div>
      <input aria-label="Find a medicine or batch" className="trail__find" placeholder="Find a medicine or batch" value={filter}
        onChange={(e) => setFilter(e.target.value)} />
      {error && <div className="trail__err" role="alert">{error}</div>}
      {loaded && !error && shown.length === 0 && <div className="trail__empty">No batches in stock.</div>}
      {shown.length > 0 && (
        <table className="trail__table">
          <thead><tr><th>Medicine</th><th>Batch</th><th>Expiry</th><th className="r">In stock</th><th className="r">Cost / pack</th><th>Check</th></tr></thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.productId + r.batchKey}>
                <td><button className="trail__link" onClick={() => setOpen(r)} aria-label={`Trail of ${r.brand} batch ${r.batchNo}`}>{r.brand || r.productId}</button></td>
                <td>{r.batchNo}{!!r.openingUnits && (
                  <small className="trail__opening" title="No bill supports this stock: it was on the shelf before bills were kept here">
                    {" "}{r.hasBill ? `\u00b7 includes ${r.openingUnits} opening` : "\u00b7 opening stock"}
                  </small>)}</td>
                <td>{r.exp || "\u2014"}</td>
                <td className="r">{r.packSize > 1 ? `${r.strips} strips + ${r.looseUnits}` : r.onHand}</td>
                <td className="r">{r.costPerPack === null ? "\u2014" : money(r.costPerPack)}{r.costBasis === "rate" && <small> listed</small>}</td>
                <td>{r.needsCount ? <span className="trail__bad">needs a count</span>
                  : !r.agreesWithShelf ? <span className="trail__bad">differs from the shelf record</span> : <span className="trail__ok">agrees</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {open && <Evidence row={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function Evidence({ row, onClose }: { row: LedgerRow; onClose: () => void }) {
  const [rev, setRev] = useState(0);
  const [data, error] = useQuery<LedgerEvidence | null>("ledger.getBatchEvidence", { productId: row.productId, batchNo: row.batchNo, _r: rev }, null);
  const [deltaStr, setDeltaStr] = useState("");
  const [reason, setReason] = useState("physical shelf count / damaged stock");
  const [shelfLoc, setShelfLoc] = useState("");
  const [actionMsg, setActionMsg] = useState("");

  const targetBatchId = data?.lots?.[0] ?? row.lots?.[0] ?? data?.sales?.[0]?.batchId ?? data?.adjustments?.[0]?.batchId ?? "";

  async function recordAdjustment() {
    const delta = Number(deltaStr);
    if (!targetBatchId || !Number.isInteger(delta) || delta === 0 || !reason.trim()) {
      setActionMsg("Enter a non-zero unit adjustment (+ or -) and a reason.");
      return;
    }
    try {
      await sendCommand({
        name: "inventory.adjust",
        payload: { batchId: targetBatchId, delta, reason: reason.trim() },
        correlation: newCorrelation(),
      });
      setDeltaStr("");
      setActionMsg(`Recorded stock adjustment (${delta > 0 ? "+" : ""}${delta} units).`);
      setRev((x) => x + 1);
    } catch (e) {
      setActionMsg("rejected: " + describe(e));
    }
  }

  async function saveLocation() {
    if (!targetBatchId || !shelfLoc.trim()) return;
    try {
      await sendCommand({
        name: "inventory.place",
        payload: { batchId: targetBatchId, locationId: shelfLoc.trim() },
        correlation: newCorrelation(),
      });
      setActionMsg(`Placed on shelf ${shelfLoc.trim()}.`);
      setShelfLoc("");
    } catch (e) {
      setActionMsg("rejected: " + describe(e));
    }
  }

  return (
    <aside className="trail__panel" role="dialog" aria-label={`Trail of ${row.brand} batch ${row.batchNo}`}>
      <div className="trail__panelhd">
        <b>{row.brand} &middot; batch {row.batchNo}</b>
        <button className="btn btn--sm btn--ghost" onClick={onClose}>Close</button>
      </div>
      {error && <div className="trail__err" role="alert">{error}</div>}
      {!data ? <div className="trail__empty">Loading&hellip;</div> : (
        <>
          <p className="trail__sum">
            Received {data.received}, sold {data.sold}, adjusted {data.adjusted}, withdrawn {data.withdrawn}
            {" "}= <b>{data.onHand}</b> in stock{data.agreesWithShelf ? "" : ` (the shelf record says ${data.holdingOnHand})`}.
            {!!data.openingUnits && ` ${data.openingUnits} of what was received is opening stock: no bill supports it.`}
          </p>
          {targetBatchId && (
            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center", marginBottom: "10px", padding: "8px", background: "var(--surface-2, #f8f6f0)", borderRadius: "6px" }}>
              <input
                type="number"
                placeholder="Adjust units (e.g. -2 or +5)"
                value={deltaStr}
                onChange={(e) => setDeltaStr(e.target.value)}
                style={{ width: "160px" }}
              />
              <input
                placeholder="Reason (damaged, missing, shelf count)"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                style={{ flex: 1, minWidth: "160px" }}
              />
              <button className="btn btn--sm" onClick={() => void recordAdjustment()}>Record count / damage</button>
              <input
                placeholder="Shelf (e.g. Rack A2)"
                value={shelfLoc}
                onChange={(e) => setShelfLoc(e.target.value)}
                style={{ width: "130px" }}
              />
              <button className="btn btn--sm btn--ghost" onClick={() => void saveLocation()}>Set shelf</button>
              {actionMsg && <small className="muted" style={{ width: "100%" }}>{actionMsg}</small>}
            </div>
          )}
          <h4>Bought on</h4>
          <table className="trail__table">
            <thead><tr><th>Distributor</th><th>Bill</th><th>Date</th><th className="r">Packs</th><th className="r">Free</th><th className="r">Rate</th><th className="r">Taxable</th></tr></thead>
            <tbody>
              {data.purchases.map((p) => (
                <tr key={p.invoiceId + p.productCode + p.packs}>
                  <td>{p.distributor}</td><td>{p.invoiceNo}</td><td>{p.date}</td>
                  <td className="r">{p.packs}</td><td className="r">{p.freePacks}</td><td className="r">{money(p.rate)}</td><td className="r">{money(p.taxable)}</td>
                </tr>
              ))}
              {data.purchases.length === 0 && <tr><td colSpan={7}>No bill line is recorded for this batch (opening stock).</td></tr>}
            </tbody>
          </table>
          <h4>Sold</h4>
          {data.sales.length === 0 ? <div className="trail__empty">Nothing sold yet.</div> : (
            <table className="trail__table">
              <thead><tr><th>Bill</th><th>When</th><th className="r">Qty</th><th className="r">Price</th></tr></thead>
              <tbody>{data.sales.map((s, i) => <tr key={i}><td>{s.doc || s.refId}</td><td>{s.at.slice(0, 10)}</td><td className="r">{-s.qty}</td><td className="r">{money(s.price)}</td></tr>)}</tbody>
            </table>
          )}
          {data.adjustments.length > 0 && (
            <>
              <h4>Adjusted or withdrawn</h4>
              <table className="trail__table">
                <tbody>{data.adjustments.map((s, i) => <tr key={i}><td>{s.at.slice(0, 10)}</td><td className="r">{s.qty}</td><td>{s.note}</td></tr>)}</tbody>
              </table>
            </>
          )}
        </>
      )}
    </aside>
  );
}

function Offers() {
  const [rows, error, loaded] = useQuery<OfferHistoryRow[]>("ledger.getOfferHistory", {}, []);
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const shown = rows.filter((r) => !filter.trim() || `${r.brand} ${r.distributor}`.toLowerCase().includes(filter.trim().toLowerCase()));
  return (
    <div>
      <input aria-label="Find a medicine or distributor" className="trail__find" placeholder="Find a medicine or distributor" value={filter}
        onChange={(e) => setFilter(e.target.value)} />
      <p className="trail__note">What each distributor charged, taken from your own bills. The net cost is after scheme and discount.</p>
      {error && <div className="trail__err" role="alert">{error}</div>}
      {loaded && !error && shown.length === 0 && <div className="trail__empty">No bills have been checked yet.</div>}
      {shown.length > 0 && (
        <table className="trail__table">
          <thead><tr><th>Medicine</th><th>Distributor</th><th>Last bill</th><th className="r">Rate</th><th className="r">Free</th><th className="r">Net / pack</th><th className="r">Discount</th></tr></thead>
          <tbody>
            {shown.map((r) => {
              const id = r.productId + "|" + r.distributor;
              return (
                <Fragment key={id}>
                  <tr>
                    <td><button className="trail__link" aria-label={`History of ${r.brand} from ${r.distributor}`} onClick={() => setOpen(open === id ? null : id)}>{r.brand}</button></td>
                    <td>{r.distributor}</td><td>{r.latest.date}</td>
                    <td className="r">{money(r.latest.rate)}</td><td className="r">{r.latest.freePacks}</td>
                    <td className="r">{r.latest.netPerPack === null ? "\u2014" : money(r.latest.netPerPack)}</td>
                    <td className="r">{bps(r.latest.discountBps)}</td>
                  </tr>
                  {open === id && r.entries.map((e, i) => (
                    <tr key={id + i} className="trail__sub">
                      <td colSpan={2}>&nbsp;&nbsp;bill {e.invoiceNo}</td><td>{e.date}</td>
                      <td className="r">{money(e.rate)}</td><td className="r">{e.freePacks}</td>
                      <td className="r">{e.netPerPack === null ? "\u2014" : money(e.netPerPack)}</td><td className="r">{bps(e.discountBps)}</td>
                    </tr>
                  ))}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}

function Names() {
  return <NamesToConfirm />;
}

function Prescriptions() {
  const [patient, setPatient] = useState("");
  const params = patient.trim().length >= 2 ? { patient: patient.trim() } : {};
  const [rows, error, loaded] = useQuery<RxLedgerEntry[]>("prescription.getLedger", params, []);
  return (
    <div>
      <p className="trail__note">Prescriptions written into the shop's records, and what has been dispensed against each. Search by the patient's name.</p>
      <div className="trail__row">
        <input aria-label="Patient name" placeholder="Patient name (blank shows all)" value={patient} onChange={(e) => setPatient(e.target.value)} />
      </div>
      {error && <div className="trail__err" role="alert">{error}</div>}
      {loaded && !error && rows.length === 0 && <div className="trail__empty">No prescriptions recorded{patient.trim() ? " for that patient" : " yet"}.</div>}
      {rows.length > 0 && (
        <table className="trail__table">
          <thead><tr><th>Patient</th><th>Prescriber</th><th>Written</th><th>Medicine and what has been dispensed</th><th /></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.prescriptionId}>
              <td>{r.patient || "\u2014"}</td><td>{r.prescriber || "\u2014"}</td><td>{r.issuedOn || "\u2014"}</td>
              <td>{r.items.map((i) => (
                <div key={i.medId + i.medName}><b>{i.medName}</b> <small className={i.overFilled ? "rx__warn" : ""}>{describeRxItem(i)}</small></div>
              ))}</td>
              <td>{r.hasPhoto ? "photo kept" : ""}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </div>
  );
}

const pct = (v: number | null) => (v === null ? "\u2014" : (v * 100).toFixed(0) + "%");

function Voice() {
  const empty: VoiceMetrics = { total: 0, added: 0, cancelled: 0, choseOther: 0, notFound: 0, corrections: 0, correctionRate: null,
    notFoundRate: null, neededConfirmation: 0, medianMsToAdd: null, byLanguage: {}, mostCorrected: [] };
  const [m, error, loaded] = useQuery<VoiceMetrics>("voice.getMetrics", {}, empty);
  const names: Record<string, string> = { "hi-IN": "Hindi", "mr-IN": "Marathi", "en-IN": "English" };
  return (
    <div>
      <p className="trail__note">How spoken requests at the counter went: what you accepted as understood, and what you had to correct. Nothing here decides anything.</p>
      {error && <div className="trail__err" role="alert">{error}</div>}
      {loaded && !error && m.total === 0 && <div className="trail__empty">No spoken requests yet.</div>}
      {m.total > 0 && (
        <>
          <table className="trail__table">
            <thead><tr><th>Language</th><th className="r">Requests</th><th className="r">Accepted</th><th className="r">Corrected</th><th className="r">Correction rate</th><th className="r">Not found</th><th className="r">Typical time to add</th></tr></thead>
            <tbody>{[["All", m] as const, ...Object.entries(m.byLanguage).map(([k, v]) => [names[k] ?? k, v] as const)].map(([label, s]) => (
              <tr key={label}>
                <td>{label}</td><td className="r">{s.total}</td><td className="r">{s.added}</td><td className="r">{s.corrections}</td>
                <td className="r">{pct(s.correctionRate)}</td><td className="r">{pct(s.notFoundRate)}</td>
                <td className="r">{s.medianMsToAdd === null ? "\u2014" : (s.medianMsToAdd / 1000).toFixed(1) + " s"}</td>
              </tr>
            ))}</tbody>
          </table>
          {m.mostCorrected.length > 0 && (
            <div className="trail__rx">
              <b>Most often corrected</b>
              <ul>{m.mostCorrected.map((w) => <li key={w.heard}>&ldquo;{w.heard}&rdquo; &times; {w.times}</li>)}</ul>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function Provisional() {
  const [data, error, loaded] = useQuery<ProvisionalView>("ledger.getProvisional", {}, { lots: [], count: 0, soldUnits: 0, reviewDue: false });
  const [risk] = useQuery<SalesAtRiskView>("ledger.getSalesAtRisk", {}, { count: 0, lots: [] });
  return (
    <div>
      <p className="trail__note">Goods that went on sale when their bill came in, before the bill was checked against the cartons.</p>
      {error && <div className="trail__err" role="alert">{error}</div>}
      {risk.count > 0 && (
        <div className="trail__risk" role="region" aria-label="Sold from goods being returned or held">
          <b>Already sold from goods you are returning or holding</b>
          <ul>
            {risk.lots.map((l) => (
              <li key={l.batchId + l.discrepancyId}>
                {l.soldUnits} sold from batch {l.batchNo} ({l.distributor} &middot; {l.invoiceNo}), {l.outcome === "return" ? "being returned" : "on hold"}
                {" "}&mdash; bills {l.sales.map((s) => s.billNo).join(", ")}
              </li>
            ))}
          </ul>
          <small>Nothing has been changed. Decide what to do about these customers.</small>
        </div>
      )}
      {data.reviewDue && (
        <div className="trail__review" role="status">
          Every other bill is checked. These {data.count} line{data.count === 1 ? "" : "s"} still stand on the bill alone &mdash; please look them over.
        </div>
      )}
      {loaded && !error && data.lots.length === 0 && <div className="trail__empty">Nothing is waiting to be checked.</div>}
      {data.lots.length > 0 && (
        <table className="trail__table">
          <thead><tr><th>Medicine</th><th>Batch</th><th>Bill</th><th className="r">Billed</th><th className="r">Sold</th><th className="r">On hand</th><th>Note</th></tr></thead>
          <tbody>{data.lots.map((l) => (
            <tr key={l.batchId}>
              <td>{l.brand}</td><td>{l.batchNo}</td><td>{l.distributor} &middot; {l.invoiceNo}</td>
              <td className="r">{l.billedUnits}</td><td className="r">{l.soldUnits}</td><td className="r">{l.onHand}</td>
              <td>{l.concern ? <span className="trail__bad">{CONCERN[l.concern] ?? l.concern}</span> : ""}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </div>
  );
}

function CustomerReturn() {
  const [billNo, setBillNo] = useState("");
  const [result, setResult] = useState<SaleReturnEvidence | null>(null);
  const [picked, setPicked] = useState<{ productId: string; batchNo: string } | null>(null);
  const [prescriptions, setPrescriptions] = useState<PrescriptionView[]>([]);
  const [msg, setMsg] = useState("");

  const look = useCallback(async (bill: string, item: { productId: string; batchNo: string } | null) => {
    setMsg("");
    try {
      const params: Record<string, unknown> = { billNo: bill };
      if (item) { params.medId = item.productId; params.batchNo = item.batchNo; }
      const r = await runQuery<SaleReturnEvidence>({ name: "ledger.getSaleReturnEvidence", params });
      setResult(r.data);
      if (!r.data.bill) setMsg("No sale with that bill number.");
      const rx = await runQuery<PrescriptionView[]>({ name: "prescription.get", params: { billNo: bill } });
      setPrescriptions(Array.isArray(rx.data) ? rx.data : []);
    } catch (e) {
      setMsg(describe(e));
    }
  }, []);

  const ev = result?.evidence;
  return (
    <div>
      <p className="trail__note">Type the number on the bill the customer brought. Pick the medicine they are returning to see what your records say. You decide.</p>
      <form className="trail__row" onSubmit={(e) => { e.preventDefault(); if (billNo.trim()) { setPicked(null); void look(billNo.trim(), null); } }}>
        <input aria-label="Bill number" placeholder="Bill number" value={billNo} onChange={(e) => setBillNo(e.target.value)} />
        <button className="btn btn--sm btn--primary" type="submit" disabled={!billNo.trim()}>Look up</button>
      </form>
      {msg && <div className="trail__err" role="alert">{msg}</div>}
      {result?.bill && (
        <>
          <table className="trail__table">
            <thead><tr><th>On bill {result.bill.billNo}</th><th>Batch</th><th className="r">Qty</th><th className="r">Price</th><th /></tr></thead>
            <tbody>{result.bill.lines.map((l, i) => (
              <tr key={i}>
                <td>{l.brand}</td><td>{l.batchNo}</td><td className="r">{l.qty}</td><td className="r">{money(l.price)}</td>
                <td><button className="btn btn--sm" aria-label={`Check ${l.brand} batch ${l.batchNo}`}
                  onClick={() => { const item = { productId: l.productId, batchNo: l.batchNo }; setPicked(item); void look(result.bill!.billNo, item); }}>Check this</button></td>
              </tr>
            ))}</tbody>
          </table>
          {picked && ev && (
            <ul className="trail__evidence">
              <li>{ev.onThisBill ? "This medicine and batch are on that bill." : "This medicine and batch are NOT on that bill."}</li>
              <li>{ev.batchEverReceived ? `This batch was received here (${ev.receivedQty}) from ${ev.receivedFrom.join(", ") || "an unrecorded bill"}; ${ev.soldQty} sold.` : "This batch was never received here."}</li>
              <li>{ev.customerBoughtBefore.length
                ? `This customer bought it before: ${ev.customerBoughtBefore.map((b) => `${b.billNo} (${b.qty})`).join(", ")}.`
                : "No earlier purchase of this by this customer."}</li>
            </ul>
          )}
          {prescriptions.length > 0 && (
            <div className="trail__rx">
              <b>Prescription kept for this bill</b>
              {prescriptions.map((p) => (
                <a key={p.prescriptionId} href={prescriptionPhotoUrl(p.prescriptionId)} target="_blank" rel="noreferrer">
                  Photo from {p.attachedAt.slice(0, 10)}{p.note ? ` \u2014 ${p.note}` : ""}
                </a>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
