import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { runQuery, type ManualScanVerification, type ScanBatchOption, type StripReadResult } from "../ipc";
import type { ProductView, ResolveResult } from "../types";
import "./ScanResolution.css";

type Props = {
  result: StripReadResult;
  photo?: string;
  onClose: () => void;
  onConfirm: (product: ProductView, batch: ScanBatchOption, verification: ManualScanVerification) => Promise<void>;
};

const batchKey = (value: string) => value.toUpperCase().replace(/[^A-Z0-9]/g, "");

export function ScanResolution({ result, photo, onClose, onConfirm }: Props) {
  const [query, setQuery] = useState(result.medName || "");
  const [product, setProduct] = useState<ProductView | null>(null);
  const [matches, setMatches] = useState<ResolveResult["exact"]>([]);
  const [options, setOptions] = useState<ScanBatchOption[]>([]);
  const [batchId, setBatchId] = useState("");
  const [labelBatch, setLabelBatch] = useState("");
  const [labelExpiry, setLabelExpiry] = useState("");
  const [checked, setChecked] = useState(false);
  const [patient, setPatient] = useState("");
  const [prescriber, setPrescriber] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const panel = useRef<HTMLElement>(null);
  const selectionVersion = useRef(0);

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    panel.current?.querySelector<HTMLInputElement>("input")?.focus();
    return () => previous?.focus();
  }, []);

  useEffect(() => {
    let cancelled = false;
    const version = selectionVersion.current;
    if (result.medId) {
      runQuery<ProductView | null>({ name: "inventory.getProduct", params: { id: result.medId } })
        .then((response) => {
          if (!cancelled && version === selectionVersion.current) setProduct(response.data);
        }).catch(() => { if (!cancelled) setMessage("Could not load the suggested medicine."); });
    }
    return () => { cancelled = true; };
  }, [result.medId]);

  useEffect(() => {
    let cancelled = false;
    if (!query.trim() || product) { setMatches([]); return; }
    const timer = window.setTimeout(() => {
      runQuery<ResolveResult>({ name: "search.resolve", params: { q: query } })
        .then((response) => { if (!cancelled) setMatches(response.data.exact.filter((item) => item.inStock)); })
        .catch(() => { if (!cancelled) setMessage("Medicine search is unavailable."); });
    }, 150);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [query, product]);

  useEffect(() => {
    let cancelled = false;
    setOptions([]);
    setBatchId("");
    setChecked(false);
    setLabelBatch("");
    setLabelExpiry("");
    if (!product) return;
    setLoading(true);
    runQuery<ScanBatchOption[]>({ name: "inventory.getProductBatches", params: { medId: product.productId } })
      .then((response) => { if (!cancelled) setOptions(response.data); })
      .catch(() => { if (!cancelled) setMessage("Could not load this medicine's batches."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [product]);

  const selected = options.find((item) => item.batchId === batchId);
  const now = new Date();
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  const scheduled = product?.schedule.toLowerCase() === "h1";
  const labelAgrees = Boolean(selected && batchKey(labelBatch) === batchKey(selected.batchNo)
    && labelExpiry === selected.exp.slice(0, 7));
  const canConfirm = Boolean(product && selected && selected.exp >= today && labelAgrees && checked
    && (!scheduled || (patient.trim() && prescriber.trim())) && !busy && !loading);

  async function confirm() {
    if (!canConfirm || !product || !selected) return;
    setBusy(true);
    setMessage("");
    try {
      await onConfirm(product, selected, { batchNo: labelBatch.trim(), expiry: labelExpiry,
        patient: scheduled ? patient.trim() : undefined, prescriber: scheduled ? prescriber.trim() : undefined });
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "The item could not be added.");
    } finally {
      setBusy(false);
    }
  }

  return createPortal(
    <div className="scan-dialog-backdrop" onClick={(event) => { if (event.target === event.currentTarget && !busy) onClose(); }}>
      <section className="scan-dialog" role="dialog" aria-modal="true" aria-labelledby="scan-title" ref={panel}
        onKeyDown={(event) => {
          if (event.key === "Escape") { event.stopPropagation(); if (!busy) onClose(); }
          if (event.key !== "Tab") return;
          const focusable = panel.current?.querySelectorAll<HTMLElement>("button:not(:disabled), input:not(:disabled), select:not(:disabled)");
          if (!focusable?.length) return;
          const first = focusable[0], last = focusable[focusable.length - 1];
          if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
          else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
        }}>
        <header><h2 id="scan-title">Resolve scan</h2><span>Not added to bill</span></header>
        <div className="scan-dialog-body">
          {photo && <img className="scan-photo" src={photo} alt="Captured medicine label" />}
          <div className="scan-observation" role="status">
            <b>{result.reason || "The strip needs verification."}</b>
            <span>Read batch: {result.read?.batch || "Unknown"}</span>
            <span>Read expiry: {result.read?.exp || "Unknown"}</span>
          </div>
          <label>Medicine
            <input value={query} aria-label="Resolve medicine" onChange={(event) => {
              selectionVersion.current += 1;
              setQuery(event.target.value); setProduct(null); setMessage("");
            }} />
          </label>
          {matches.length > 0 && <div className="scan-matches">{matches.map((item) => (
            <button key={item.productId} onClick={() => {
              selectionVersion.current += 1;
              setProduct(item); setQuery(item.brand); setMatches([]); setMessage("");
            }}><b>{item.brand}</b><span>{item.strength} · {item.form}</span></button>
          ))}</div>}
          {product && <p className="scan-product">{product.brand} · {product.molecule} · {product.strength} · {product.form} · Pack {product.packSize}</p>}
          <label>Stock batch
            <select aria-label="Stock batch" value={batchId} disabled={!product || loading || busy} onChange={(event) => { setBatchId(event.target.value); setChecked(false); }}>
              <option value="">{loading ? "Loading batches..." : "Select a batch"}</option>
              {options.map((item) => <option key={item.batchId} value={item.batchId} disabled={item.exp < today}>
                {item.batchNo} · {item.exp} · {item.qty} {product && product.packSize > 1 ? "tablets" : "units"}{item.exp < today ? " · Expired" : ""}
              </option>)}
            </select>
          </label>
          <div className="scan-label-fields">
            <label>Batch on physical label<input aria-label="Batch on physical label" value={labelBatch} onChange={(event) => { setLabelBatch(event.target.value); setChecked(false); }} /></label>
            <label>Expiry on physical label<input aria-label="Expiry on physical label" type="month" value={labelExpiry} onChange={(event) => { setLabelExpiry(event.target.value); setChecked(false); }} /></label>
          </div>
          {selected && labelBatch && labelExpiry && !labelAgrees && <p className="scan-error" role="alert">The label does not match this stock batch.</p>}
          <label className="scan-attestation"><input type="checkbox" checked={checked} onChange={(event) => setChecked(event.target.checked)} />Medicine, strength, form and pack checked</label>
          {scheduled && <div className="scan-label-fields">
            <label>Patient<input value={patient} onChange={(event) => setPatient(event.target.value)} /></label>
            <label>Prescriber<input value={prescriber} onChange={(event) => setPrescriber(event.target.value)} /></label>
          </div>}
          {message && <p className="scan-error" role="alert">{message}</p>}
        </div>
        <footer><button className="btn btn--ghost" disabled={busy} onClick={onClose}>Back to scan</button><button className="btn btn--primary" disabled={!canConfirm} onClick={confirm}>{busy ? "Adding..." : "Add verified item"}</button></footer>
      </section>
    </div>, document.body,
  );
}