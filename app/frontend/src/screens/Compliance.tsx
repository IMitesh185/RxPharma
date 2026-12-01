import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import { RecallBuyers } from "../components/RecallBuyers";
import type {
  CctvRefView,
  ExpiringBatchView,
  InspectionView,
  LicenceView,
  ProduceResult,
  RecallExposureView,
  RecallView,
} from "../types";

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

const PRODUCE_KINDS: { id: string; label: string }[] = [
  { id: "register", label: "Schedule H1 Register" },
  { id: "coldChain", label: "Cold Chain Log" },
  { id: "licence", label: "Drug Licence" },
  { id: "recalls", label: "Recalls" },
  { id: "retainedRx", label: "Retained Prescriptions" },
];

// W9 · Compliance & Readiness — "could I prove it today?" A batch-scoped recall
// with the full buyer trace, and the inspector's read-only produce.
// All reconstruction is the backend's; this screen only asks and renders.
export function Compliance() {
  const [lots, setLots] = useState<ExpiringBatchView[]>([]);
  const [lotSearch, setLotSearch] = useState("");
  const [recalls, setRecalls] = useState<RecallView[]>([]);
  const [exposure, setExposure] = useState<RecallExposureView | null>(null);
  const [licence, setLicence] = useState<LicenceView | null>(null);
  const [inspections, setInspections] = useState<InspectionView[]>([]);
  const [cctvRefs, setCctvRefs] = useState<CctvRefView[]>([]);
  const [tab, setTab] = useState<"recalls" | "records" | "cctv">("recalls");
  const [produced, setProduced] = useState<ProduceResult | null>(null);
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [lo, re, li, ins, cctv] = await Promise.all([
        runQuery<ExpiringBatchView[]>({ name: "inventory.getExpiring", params: {} }),
        runQuery<RecallView[]>({ name: "recall.getRecalls", params: {} }),
        runQuery<LicenceView | null>({ name: "compliance.getLicence", params: {} }),
        runQuery<InspectionView[]>({ name: "compliance.getInspections", params: {} }),
        runQuery<CctvRefView[]>({ name: "cctv.getReferences", params: {} }),
      ]);
      setLots(lo.data);
      setRecalls(re.data);
      setLicence(li.data);
      setInspections(ins.data);
      setCctvRefs(Array.isArray(cctv.data) ? cctv.data : []);
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function run(name: string, payload: Record<string, unknown>, ok: string) {
    try {
      const r = await sendCommand({ name, payload, correlation: newCorrelation() });
      setMsg(ok);
      await refresh();
      return r;
    } catch (e) {
      setMsg("rejected: " + describe(e));
      return null;
    }
  }

  async function loadExposure(recallId: string) {
    try {
      const r = await runQuery<RecallExposureView | null>({ name: "recall.getExposure", params: { recallId } });
      setExposure(r.data);
    } catch (e) {
      setMsg(describe(e));
    }
  }

  async function produce(kind: string) {
    try {
      const r = await sendCommand({ name: "compliance.produce", payload: { kind }, correlation: newCorrelation() });
      setProduced(r.result as unknown as ProduceResult);
      await refresh();
      setMsg(`produced ${kind} (read-only)`);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  const shownLots = lots.filter((b) => {
    if (!lotSearch.trim()) return true;
    const q = lotSearch.trim().toLowerCase();
    return `${b.brand ?? ""} ${b.batchNo}`.toLowerCase().includes(q);
  });

  return (
    <div className="cmp">
      <header className="page-head">
        <div className="page-head__text">
          <h1 className="page-head__title">Compliance</h1>
          <p className="page-head__sub">Batch recalls, inspector records, and CCTV security timestamps.</p>
        </div>
        <div className="seg-tabs" role="tablist" aria-label="Compliance sections">
          <button role="tab" aria-selected={tab === "recalls"} className={"seg-tab" + (tab === "recalls" ? " is-active" : "")} onClick={() => setTab("recalls")}>
            Batch Recalls
          </button>
          <button role="tab" aria-selected={tab === "records"} className={"seg-tab" + (tab === "records" ? " is-active" : "")} onClick={() => setTab("records")}>
            Inspector Records
          </button>
          <button role="tab" aria-selected={tab === "cctv"} className={"seg-tab" + (tab === "cctv" ? " is-active" : "")} onClick={() => setTab("cctv")}>
            CCTV &amp; Security Log ({cctvRefs.length})
          </button>
        </div>
      </header>
      <div className="rx-singlepane">
        {tab === "recalls" && (
        <section className="pane">
          <h3>Recall</h3>
          <span className="muted">Recalls apply to a specific batch and identify every buyer.</span>

          <h4 className="cmp__h">Stock lots ({shownLots.length})</h4>
          <input className="cmp__filter" placeholder="Find by medicine or batch number…" value={lotSearch} onChange={(e) => setLotSearch(e.target.value)} />
          <div className="cmp__lotswrap">
          <table className="tbl">
            <thead><tr><th>Medicine &amp; Batch</th><th>Status</th><th className="ta-right">Qty</th><th></th></tr></thead>
            <tbody>
              {shownLots.slice(0, 60).map((b) => (
                <tr key={b.batchId}>
                  <td><b>{b.brand || b.productId}</b><div className="mono">{b.batchNo}</div></td>
                  <td><span className={"pill pill--" + b.status}>{b.status.replace(/_/g, " ")}</span></td>
                  <td className="ta-right">{b.qty}</td>
                  <td className="ta-right">
                    {b.status !== "recalled" && (
                      <button className="btn btn--sm" onClick={() => run("recall.issue", { batchId: b.batchId, reason: "quality defect" }, "recall issued")}>Recall</button>
                    )}
                  </td>
                </tr>
              ))}
              {shownLots.length === 0 && <tr><td colSpan={4} className="muted">No matching stock lots.</td></tr>}
            </tbody>
          </table>
          </div>

          <h4 className="cmp__h">Recalls</h4>
          <div className="cmp__recalls">
            {recalls.length === 0 && <span className="muted">None issued.</span>}
            {recalls.map((r) => (
              <div key={r.recallId} className="cmp__recall">
                <div className="cmp__recallhead">
                  <b>{r.brand || "Batch"} {r.batchNo}</b>
                  {r.lotCount > 1 && <span className="muted">{r.lotCount} lots</span>}
                  <span className={"pill pill--" + r.status}>{r.status.replace(/_/g, " ")}</span>
                  <span className="muted">{r.buyerCount} buyer(s)</span>
                </div>
                <div className="cmp__recallbtns">
                  <button className="btn btn--sm" onClick={() => run("recall.computeExposure", { recallId: r.recallId }, "exposure computed").then(() => loadExposure(r.recallId))}>Compute exposure</button>
                  <button className="btn btn--sm" onClick={() => loadExposure(r.recallId)}>View buyers</button>
                  {r.status !== "withdrawn" && (
                    <button className="btn btn--sm btn--primary" onClick={() => run("recall.withdraw", { recallId: r.recallId }, "batch withdrawn — blocked at the Counter")}>Withdraw</button>
                  )}
                </div>
              </div>
            ))}
          </div>

          {exposure && (
            <RecallBuyers
              exposure={exposure}
              onNotify={() => {
                void run("recall.notifyCustomers", { recallId: exposure.recallId }, "messages queued for the customers who agreed")
                  .then(() => loadExposure(exposure.recallId));
              }}
              onContacted={(buyer, how) => {
                void run("recall.markContacted", buyer.customerId
                  ? { recallId: exposure.recallId, customerId: buyer.customerId, how }
                  : { recallId: exposure.recallId, saleId: buyer.saleId, how }, "noted")
                  .then(() => loadExposure(exposure.recallId));
              }} />
          )}
          {msg && <span className="status">{msg}</span>}
        </section>
        )}

        {tab === "records" && (
        <section className="pane">
          <h3>Inspector records</h3>
          {licence && (
            <div className={"cmp__licence cmp__licence--" + licence.status}>
              <b>Licence {licence.number}</b>
              <span className="muted">{licence.holder} · valid till {licence.validTill}</span>
              <span className={"pill pill--" + licence.status}>{licence.status.replace(/_/g, " ")}</span>
            </div>
          )}

          <div className="cmp__produce">
            {PRODUCE_KINDS.map((k) => (
              <button key={k.id} className="btn btn--sm" onClick={() => produce(k.id)}>{k.label}</button>
            ))}
          </div>
          <span className="muted">Generates a read-only inspection copy without altering saved records.</span>

          {produced && (
            <div className="cmp__artifact">
              <b>{produced.kind} · produced {produced.producedAt}</b>
              <pre className="mono">{JSON.stringify(produced.artifact, null, 2)}</pre>
            </div>
          )}

          <h4 className="cmp__h">Inspection log</h4>
          <div className="cmp__inspections">
            {inspections.length === 0 && <span className="muted">Nothing produced yet.</span>}
            {inspections.map((i) => (
              <div key={i.id} className="muted">{i.date} · {i.kind}</div>
            ))}
          </div>
          {msg && <span className="status">{msg}</span>}
        </section>
        )}

        {tab === "cctv" && (
        <section className="pane">
          <h3>CCTV &amp; Security Timestamp Log</h3>
          <span className="muted">Sensitive events (cash counts, Udhaar approvals, returns, and Owner Present/Away toggles) indexed with ±30s camera windows.</span>
          <table className="tbl">
            <thead><tr><th>Time &amp; Camera</th><th>Event</th><th>Clip Window</th><th className="ta-right">Status</th></tr></thead>
            <tbody>
              {cctvRefs.slice(0, 50).map((c) => (
                <tr key={c.refId}>
                  <td>
                    <div className="mono" style={{ fontSize: "0.82rem" }}>{c.occurredAt.replace("T", " ").slice(0, 19)}</div>
                    <small className="muted">{c.cameraLabel}{c.dvrName ? ` · ${c.dvrName}` : ""}</small>
                  </td>
                  <td>
                    <b>{c.eventType.replace(/_/g, " ")}</b>
                    <div className="muted" style={{ fontSize: "0.84rem" }}>{c.summary}</div>
                  </td>
                  <td className="mono" style={{ fontSize: "0.82rem" }}>
                    {c.clipStartIso.slice(11, 19)} – {c.clipEndIso.slice(11, 19)}
                  </td>
                  <td className="ta-right">
                    {c.reviewStatus === "reviewed"
                      ? <span className="ok">Reviewed</span>
                      : <button className="btn btn--sm" onClick={() => void run("cctv.markReviewed", { refId: c.refId }, "CCTV event marked reviewed")}>Mark reviewed</button>}
                  </td>
                </tr>
              ))}
              {cctvRefs.length === 0 && <tr><td colSpan={4} className="muted">No flagged CCTV reference events yet.</td></tr>}
            </tbody>
          </table>
          {msg && <span className="status">{msg}</span>}
        </section>
        )}
      </div>
    </div>
  );
}
