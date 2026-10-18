import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type {
  InboundView,
  InvoiceLineView,
  OcrProposal,
  ProvenanceView,
  ReceiptView,
} from "../types";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return `${r.code}${r.message ? " \u2014 " + r.message : ""}`;
  }
  return String(e);
}

type VerifyInput = { batchNo: string; exp: string; mrp: number; receivedQty: number };
type Created = { lineId: string; batchId: string; medId: string; qty: number };

const BLANK = {
  distributor: "MediSupply Distributors",
  invoiceNo: "",
  date: "2025-06-14",
  medId: "",
  medName: "Crocin 650mg",
  orderedQty: 50,
  batchNo: "CR650-2506",
  exp: "2027-03-31",
  mrp: 3200,
  rate: 2200,
};

// PRESERVED FOR LATER — the manual "Import an invoice" (M2) goods-in chain:
// import (OCR draft) -> verify -> discrepancy/credit-note -> accept -> shelve,
// then trace provenance. Removed from the Receiving screen on 2026-08-06 in
// favour of the auto-download (MailImport); re-render <ImportInvoice /> to restore.
export function ImportInvoice() {
  const [inbound, setInbound] = useState<InboundView[]>([]);
  const [form, setForm] = useState({ ...BLANK });
  const [receipt, setReceipt] = useState<ReceiptView | null>(null);
  const [vin, setVin] = useState<Record<string, VerifyInput>>({});
  const [batches, setBatches] = useState<Created[]>([]);
  const [placed, setPlaced] = useState<string[]>([]);
  const [prov, setProv] = useState<ProvenanceView | null>(null);
  const [msg, setMsg] = useState("");

  const refreshInbound = useCallback(async () => {
    try {
      const r = await runQuery<InboundView[]>({ name: "receiving.getInbound", params: {} });
      setInbound(r.data);
    } catch (e) {
      setMsg("backend not reachable: " + describe(e));
    }
  }, []);

  useEffect(() => {
    refreshInbound();
  }, [refreshInbound]);

  function seedVin(rcpt: ReceiptView) {
    const next: Record<string, VerifyInput> = {};
    for (const l of rcpt.invoice?.lines ?? []) {
      next[l.lineId] = {
        batchNo: l.batchNo,
        exp: l.exp,
        mrp: l.mrp,
        receivedQty: l.receivedQty || l.orderedQty,
      };
    }
    setVin(next);
  }

  const loadReceipt = useCallback(async (receiptId: string) => {
    const r = await runQuery<ReceiptView | null>({ name: "receiving.getReceipt", params: { id: receiptId } });
    if (r.data) {
      setReceipt(r.data);
      seedVin(r.data);
    }
  }, []);

  async function ocrDraft() {
    try {
      const r = await runQuery<OcrProposal>({ name: "receiving.ocrPropose", params: {} });
      const ln = r.data.lines[0];
      setForm({
        distributor: r.data.distributor,
        invoiceNo: r.data.invoiceNo,
        date: r.data.date,
        medId: ln.medId,
        medName: ln.medName,
        orderedQty: ln.orderedQty,
        batchNo: ln.batchNo,
        exp: ln.exp, // deliberately blank/low-confidence -> pharmacist completes it
        mrp: ln.mrp,
        rate: ln.rate,
      });
      setMsg("OCR draft loaded \u2014 confidence low on expiry, please complete before verifying.");
    } catch (e) {
      setMsg(describe(e));
    }
  }

  async function importAndOpen() {
    try {
      const imp = await sendCommand({
        name: "receiving.importInvoice",
        payload: {
          distributor: form.distributor,
          invoiceNo: form.invoiceNo,
          date: form.date,
          source: "ocr",
          lines: [{
            medId: form.medId, medName: form.medName, orderedQty: form.orderedQty,
            batchNo: form.batchNo, exp: form.exp, mrp: form.mrp, rate: form.rate,
          }],
        },
        correlation: newCorrelation(),
      });
      const invoiceId = imp.result.invoiceId as string;
      const open = await sendCommand({
        name: "receiving.openReceipt",
        payload: { invoiceId },
        correlation: newCorrelation(),
      });
      setBatches([]);
      setPlaced([]);
      await loadReceipt(open.result.receiptId as string);
      await refreshInbound();
      setMsg("imported \u2014 verify each line against the physical goods.");
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function resumeInbound(invoiceId: string) {
    try {
      const open = await runQuery<{ receiptId: string; invoiceId: string }[]>({
        name: "receiving.getOpenReceipts", params: {},
      });
      const found = open.data.find((r) => r.invoiceId === invoiceId);
      const rid = found
        ? found.receiptId
        : ((await sendCommand({ name: "receiving.openReceipt", payload: { invoiceId }, correlation: newCorrelation() })).result.receiptId as string);
      setBatches([]);
      setPlaced([]);
      await loadReceipt(rid);
    } catch (e) {
      setMsg(describe(e));
    }
  }

  async function verify(line: InvoiceLineView) {
    if (!receipt) return;
    const v = vin[line.lineId];
    try {
      await sendCommand({
        name: "receiving.verifyLine",
        payload: { receiptId: receipt.receiptId, lineId: line.lineId, batchNo: v.batchNo, exp: v.exp, mrp: v.mrp, receivedQty: v.receivedQty },
        correlation: newCorrelation(),
      });
      await loadReceipt(receipt.receiptId);
      setMsg(`verified ${line.medName}`);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function raiseShort(line: InvoiceLineView) {
    if (!receipt) return;
    const v = vin[line.lineId];
    const shortfall = line.orderedQty - v.receivedQty;
    if (shortfall <= 0) {
      setMsg("no shortfall on this line");
      return;
    }
    try {
      const d = await sendCommand({
        name: "receiving.raiseDiscrepancy",
        payload: { receiptId: receipt.receiptId, lineId: line.lineId, kind: "short", qty: shortfall },
        correlation: newCorrelation(),
      });
      await sendCommand({
        name: "receiving.expectCreditNote",
        payload: { discrepancyId: d.result.discrepancyId, amount: shortfall * line.rate },
        correlation: newCorrelation(),
      });
      await loadReceipt(receipt.receiptId);
      setMsg(`raised short ${shortfall} + expected credit note ${money(shortfall * line.rate)}`);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function accept() {
    if (!receipt) return;
    try {
      const r = await sendCommand({
        name: "receiving.acceptGoods",
        payload: { receiptId: receipt.receiptId },
        correlation: newCorrelation(),
      });
      setBatches((r.result.batches as Created[]) ?? []);
      await loadReceipt(receipt.receiptId);
      await refreshInbound();
      setMsg(`accepted \u2014 ${(r.result.batches as Created[]).length} batch(es) created${r.result.withDiscrepancy ? " (with discrepancy)" : ""}.`);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function shelve(b: Created) {
    try {
      await sendCommand({
        name: "inventory.place",
        payload: { batchId: b.batchId, locationId: "shelf-A" },
        correlation: newCorrelation(),
      });
      setPlaced((p) => [...p, b.batchId]);
      setMsg(`shelved ${b.batchId.slice(0, 8)} \u2014 now saleable at the Counter (FEFO).`);
    } catch (e) {
      setMsg("rejected: " + describe(e));
    }
  }

  async function trace(batchId: string) {
    try {
      const r = await runQuery<ProvenanceView | null>({ name: "search.provenance", params: { batch: batchId } });
      setProv(r.data);
    } catch (e) {
      setMsg(describe(e));
    }
  }

  const rc = receipt;
  const accepted = rc?.status.startsWith("accepted") ?? false;

  return (
    <div className="recv">
      <div className="recv__grid">
        <section className="pane">
          <h3>Import an invoice</h3>
          <div className="recv__form">
            <label>Distributor<input value={form.distributor} onChange={(e) => setForm({ ...form, distributor: e.target.value })} /></label>
            <label>Invoice no<input value={form.invoiceNo} onChange={(e) => setForm({ ...form, invoiceNo: e.target.value })} placeholder="MS-2506-0043" /></label>
            <label>Date<input value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} /></label>
            <div className="recv__line">
              <label>Medicine (as on bill)<input value={form.medName} onChange={(e) => setForm({ ...form, medName: e.target.value })} placeholder="e.g. Crocin 650mg" /></label>
              <label>Ordered<input type="number" value={form.orderedQty} onChange={(e) => setForm({ ...form, orderedQty: Number(e.target.value) })} /></label>
              <label>Batch no<input value={form.batchNo} onChange={(e) => setForm({ ...form, batchNo: e.target.value })} /></label>
              <label>Expiry<input value={form.exp} onChange={(e) => setForm({ ...form, exp: e.target.value })} placeholder="YYYY-MM-DD" /></label>
              <label>MRP (paise)<input type="number" value={form.mrp} onChange={(e) => setForm({ ...form, mrp: Number(e.target.value) })} /></label>
              <label>Rate (paise)<input type="number" value={form.rate} onChange={(e) => setForm({ ...form, rate: Number(e.target.value) })} /></label>
            </div>
            <div className="recv__actions">
              <button className="btn" onClick={ocrDraft}>OCR draft</button>
              <button className="btn btn--primary" disabled={!form.invoiceNo} onClick={importAndOpen}>Import &amp; open receipt</button>
            </div>
          </div>

          <h3 className="recv__h">Inbound</h3>
          <div className="recv__inbound">
            {inbound.length === 0 && <span className="muted">Nothing waiting.</span>}
            {inbound.map((i) => (
              <button key={i.invoiceId} className="recv__inbounditem" onClick={() => resumeInbound(i.invoiceId)}>
                <b>{i.invoiceNo}</b>
                <span className="muted">{i.distributor} · {i.status} · {i.lineCount} line(s)</span>
              </button>
            ))}
          </div>
        </section>

        <section className="pane">
          {!rc && <span className="muted">Import or select an invoice to begin.</span>}
          {rc && (
            <>
              <h3>
                Receipt — {rc.invoice?.invoiceNo} <span className={"pill pill--" + rc.status}>{rc.status.replace(/_/g, " ")}</span>
              </h3>
              <div className="muted recv__meta">{rc.invoice?.distributor} · {rc.invoice?.date}</div>

              <table className="tbl recv__lines">
                <thead>
                  <tr><th>medicine</th><th>batch / exp</th><th className="ta-right">ord</th><th className="ta-right">recv</th><th>MRP</th><th></th></tr>
                </thead>
                <tbody>
                  {(rc.invoice?.lines ?? []).map((l) => {
                    const v = vin[l.lineId];
                    if (!v) return null;
                    return (
                      <tr key={l.lineId}>
                        <td>
                          {l.medName || l.medId}
                          {l.matchedBrand && l.matchedBrand !== l.medName && <span className="pill pill--loc">&rarr; {l.matchedBrand}</span>}
                          {l.confidence < 0.7 && <span className="tag tag--warn">OCR {(l.confidence * 100) | 0}%</span>}
                        </td>
                        <td>
                          <input className="mini" value={v.batchNo} disabled={accepted} onChange={(e) => setVin({ ...vin, [l.lineId]: { ...v, batchNo: e.target.value } })} />
                          <input className="mini" value={v.exp} placeholder="YYYY-MM-DD" disabled={accepted} onChange={(e) => setVin({ ...vin, [l.lineId]: { ...v, exp: e.target.value } })} />
                        </td>
                        <td className="ta-right">{l.orderedQty}</td>
                        <td className="ta-right">
                          <input className="mini mini--num" type="number" value={v.receivedQty} disabled={accepted} onChange={(e) => setVin({ ...vin, [l.lineId]: { ...v, receivedQty: Number(e.target.value) } })} />
                        </td>
                        <td>{money(v.mrp)}</td>
                        <td className="recv__rowbtns">
                          {l.verified ? <span className="ok">✓ verified</span> : <button className="btn btn--sm" disabled={accepted} onClick={() => verify(l)}>Verify</button>}
                          {!accepted && v.receivedQty < l.orderedQty && <button className="btn btn--sm" onClick={() => raiseShort(l)}>Short?</button>}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              {rc.discrepancies.length > 0 && (
                <div className="recv__disc">
                  <b>Discrepancies</b>
                  {rc.discrepancies.map((d) => (
                    <div key={d.discrepancyId} className="recv__discitem">
                      <span className="tag tag--warn">{d.kind}</span> qty {d.qty} · {d.status.replace(/_/g, " ")}
                      {d.expectedCn > 0 && <span> · credit note {money(d.expectedCn)}</span>}
                    </div>
                  ))}
                </div>
              )}

              <div className="recv__actions">
                {!accepted && <button className="btn btn--primary" onClick={accept}>Accept goods</button>}
                {accepted && <span className="ok">Goods accepted — shelve the batches below.</span>}
              </div>

              {batches.length > 0 && (
                <div className="recv__batches">
                  <b>Batches created</b>
                  {batches.map((b) => (
                    <div key={b.batchId} className="recv__batch">
                      <span className="mono">{b.batchId.slice(0, 12)}…</span>
                      <span className="muted">{b.medId} · qty {b.qty}</span>
                      {placed.includes(b.batchId)
                        ? <span className="ok">✓ shelved</span>
                        : <button className="btn btn--sm" onClick={() => shelve(b)}>Shelve</button>}
                      <button className="btn btn--sm" onClick={() => trace(b.batchId)}>Trace (U2)</button>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
          <span className="status">{msg}</span>
        </section>
      </div>

      {prov && (
        <aside className="drawer">
          <div className="drawer__head">
            <b>Provenance — where did this come from?</b>
            <button className="linklike" onClick={() => setProv(null)}>close</button>
          </div>
          <div className="drawer__body">
            <div className="mono">{prov.batchId}</div>
            <div className="muted">{prov.batchNo} · exp {prov.exp}</div>
            {prov.origin ? (
              <div className="drawer__sec">
                <span className="drawer__label">Origin</span>
                <div>{prov.origin.distributor}</div>
                <div className="muted">invoice {prov.origin.invoiceNo} · {prov.origin.date}</div>
              </div>
            ) : <div className="muted">No origin invoice on record.</div>}
            <div className="drawer__sec">
              <span className="drawer__label">Sold to ({prov.buyers.length})</span>
              {prov.buyers.length === 0 && <span className="muted">Not yet dispensed.</span>}
              {prov.buyers.map((b) => (
                <div key={b.saleId} className="muted">{b.customerId ?? "walk-in"} · qty {b.qty}</div>
              ))}
            </div>
          </div>
        </aside>
      )}
    </div>
  );
}
