import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import { RecallBuyers } from "../components/RecallBuyers";
import type {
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

const PRODUCE_KINDS = ["register", "coldChain", "licence", "recalls", "retainedRx"];

// W9 · Compliance & Readiness — "could I prove it today?" A batch-scoped recall
// with the full buyer trace (O-4/O-12), and the inspector's read-only produce
// (O-3). All reconstruction is the backend's; this screen only asks and renders.
export function Compliance() {
  const [lots, setLots] = useState<ExpiringBatchView[]>([]);
  const [recalls, setRecalls] = useState<RecallView[]>([]);
  const [exposure, setExposure] = useState<RecallExposureView | null>(null);
  const [licence, setLicence] = useState<LicenceView | null>(null);
  const [inspections, setInspections] = useState<InspectionView[]>([]);
  const [produced, setProduced] = useState<ProduceResult | null>(null);
  const [msg, setMsg] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [lo, re, li, ins] = await Promise.all([
        runQuery<ExpiringBatchView[]>({ name: "inventory.getExpiring", params: {} }),
        runQuery<RecallView[]>({ name: "recall.getRecalls", params: {} }),
        runQuery<LicenceView | null>({ name: "compliance.getLicence", params: {} }),
        runQuery<InspectionView[]>({ name: "compliance.getInspections", params: {} }),
      ]);
      setLots(lo.data);
      setRecalls(re.data);
      setLicence(li.data);
      setInspections(ins.data);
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

  return (
    <div className="cmp">
      <div className="cmp__grid">
        <section className="pane">
          <h3>Recall</h3>
          <span className="muted">A recall is batch-scoped and reaches every buyer (O-4/O-12).</span>

          <h4 className="cmp__h">Stock lots</h4>
          <table className="tbl">
            <thead><tr><th>batch</th><th>status</th><th className="ta-right">qty</th><th></th></tr></thead>
            <tbody>
              {lots.map((b) => (
                <tr key={b.batchId}>
                  <td className="mono">{b.batchNo}</td>
                  <td><span className={"pill pill--" + b.status}>{b.status.replace(/_/g, " ")}</span></td>
                  <td className="ta-right">{b.qty}</td>
                  <td className="ta-right">
                    {b.status !== "recalled" && (
                      <button className="btn btn--sm" onClick={() => run("recall.issue", { batchId: b.batchId, reason: "quality defect" }, "recall issued")}>Recall</button>
                    )}
                  </td>
                </tr>
              ))}
              {lots.length === 0 && <tr><td colSpan={4} className="muted">No stock on the shelf.</td></tr>}
            </tbody>
          </table>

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
        </section>

        <section className="pane">
          <h3>Inspector · produce</h3>
          {licence && (
            <div className={"cmp__licence cmp__licence--" + licence.status}>
              <b>Licence {licence.number}</b>
              <span className="muted">{licence.holder} · valid till {licence.validTill}</span>
              <span className={"pill pill--" + licence.status}>{licence.status.replace(/_/g, " ")}</span>
            </div>
          )}

          <div className="cmp__produce">
            {PRODUCE_KINDS.map((k) => (
              <button key={k} className="btn btn--sm" onClick={() => produce(k)}>{k}</button>
            ))}
          </div>
          <span className="muted">Produce reconstructs the retained record read-only — it never mutates it (O-3).</span>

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
          <span className="status">{msg}</span>
        </section>
      </div>
    </div>
  );
}
