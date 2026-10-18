import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Maximize2, Printer, X } from "lucide-react";
import { newCorrelation, printPreview, runQuery } from "../ipc";
import { printError, sendSavedBillToPrinter, type PaperMode, type PrintHistory, type RenderedBill, type SavedBill, type ShopSettings } from "../printing";
import "./BillPrintDialog.css";

export function BillPreview({ rendered, title }: { rendered: RenderedBill; title: string }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [fit, setFit] = useState(1);
  const [zoom, setZoom] = useState<number | null>(null);
  const scale = zoom ?? fit;

  function resizePage() {
    const contents = frame.current?.contentDocument;
    if (!contents?.head) return;
    let style = contents.getElementById("preview-scale");
    if (!style) { style = contents.createElement("style"); style.id = "preview-scale"; contents.head.appendChild(style); }
    style.textContent = `@media screen { .sheet { zoom: ${scale}; } } @media print { .sheet { zoom: 1 !important; } }`;
  }

  useEffect(() => {
    const element = frame.current;
    if (!element) return;
    const measure = () => setFit(Math.max(0.1, Math.min(1, (element.clientWidth - 16) / (rendered.width * 96 / 25.4))));
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [rendered.width]);

  useEffect(resizePage, [scale, rendered.html]);

  return <div className="bill-preview">
    <div className="bill-preview-zoom"><label>Zoom<input aria-label={`${title} zoom`} type="range" min={10} max={150} value={Math.round(scale * 100)} onChange={event => setZoom(Number(event.target.value) / 100)} /></label>
      <output>{Math.round(scale * 100)}%</output><button title="Fit paper to preview" aria-label="Fit paper to preview" onClick={() => setZoom(null)}><Maximize2 size={16} /></button></div>
    <iframe ref={frame} title={title} tabIndex={-1} sandbox="allow-same-origin" srcDoc={rendered.html} onLoad={resizePage} />
  </div>;
}

export function BillPrintDialog({ saleId, onClose, initialMode }: { saleId: string; onClose: () => void; initialMode?: PaperMode }) {
  const [settings, setSettings] = useState<ShopSettings | null>(null);
  const [bill, setBill] = useState<SavedBill | null>(null);
  const [mode, setMode] = useState<PaperMode>(initialMode ?? "preprinted");
  const [rendered, setRendered] = useState<RenderedBill | null>(null);
  const [history, setHistory] = useState<PrintHistory[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const printing = useRef(false);
  const correlation = useRef<string | null>(null);
  const dialog = useRef<HTMLElement>(null);

  useEffect(() => {
    let cancelled = false;
    const previous = document.activeElement as HTMLElement | null;
    dialog.current?.querySelector<HTMLButtonElement>("button")?.focus();
    Promise.all([
      runQuery<ShopSettings>({ name: "printing.getSettings", params: {} }),
      runQuery<SavedBill | null>({ name: "printing.getBill", params: { saleId } }),
      runQuery<PrintHistory[]>({ name: "printing.getHistory", params: { saleId } }),
    ]).then(([config, document, jobs]) => {
      if (cancelled) return;
      setSettings(config.data); setBill(document.data); setHistory(jobs.data);
      setMode(initialMode ?? config.data.printing.defaultMode);
      if (!document.data) setMessage("No saved print copy was found for this bill.");
    }).catch(error => { if (!cancelled) setMessage(printError(error)); });
    return () => { cancelled = true; previous?.focus(); };
  }, [saleId, initialMode]);

  useEffect(() => {
    let cancelled = false;
    setRendered(null); correlation.current = null;
    if (!settings || !bill || !settings.printing.configured) return;
    setMessage("");
    printPreview({ settings, mode, saleId, guides: true }).then(document => {
      if (!cancelled) setRendered(document);
    }).catch(error => { if (!cancelled) setMessage(printError(error)); });
    return () => { cancelled = true; };
  }, [settings, mode, saleId, bill]);

  async function print() {
    if (printing.current || !rendered) return;
    printing.current = true;
    setBusy(true); setMessage("");
    correlation.current ??= newCorrelation();
    try {
      const result = await sendSavedBillToPrinter(saleId, mode, correlation.current);
      setMessage(result.message); correlation.current = null;
      try { setHistory((await runQuery<PrintHistory[]>({ name: "printing.getHistory", params: { saleId } })).data); }
      catch { setMessage(`${result.message} Print history could not be refreshed.`); }
    } catch (error) { setMessage(printError(error)); }
    finally { printing.current = false; setBusy(false); }
  }

  return createPortal(<div className="bill-print-backdrop" onClick={event => { if (event.target === event.currentTarget && !busy) onClose(); }}>
    <section className="bill-print-dialog" ref={dialog} role="dialog" aria-modal="true" aria-label="Saved bill"
      onKeyDown={event => {
        if (event.key === "Escape") { event.stopPropagation(); if (!busy) onClose(); }
        if (event.key !== "Tab") return;
        const controls = dialog.current?.querySelectorAll<HTMLElement>("button:not(:disabled),select:not(:disabled),a[href]");
        if (!controls?.length) return;
        if (event.shiftKey && document.activeElement === controls[0]) { event.preventDefault(); controls[controls.length - 1].focus(); }
        else if (!event.shiftKey && document.activeElement === controls[controls.length - 1]) { event.preventDefault(); controls[0].focus(); }
      }}>
      <header><div><h2>{bill?.billNo || "Saved bill"}</h2><span>{bill?.customerName || "Walk-in customer"}{bill ? ` · ₹${(bill.total / 100).toFixed(2)}` : ""}</span></div>
        <button aria-label="Close bill" title="Close bill" disabled={busy} onClick={onClose}><X /></button></header>
      <div className="bill-print-toolbar">
        {settings?.printing.plainPaperEnabled ? <label>Paper<select aria-label="Paper for this print" value={mode} disabled={busy} onChange={event => setMode(event.target.value as PaperMode)}>
          <option value="preprinted">Pre-printed paper</option><option value="plain">Plain Paper</option>
        </select></label> : <span>Configured paper</span>}
        {rendered && <span>{rendered.width} × {rendered.height} mm · {rendered.pages} page{rendered.pages === 1 ? "" : "s"}</span>}
        {history.length > 0 && <details className="bill-print-history"><summary>{history.length} print request{history.length === 1 ? "" : "s"}</summary>
          <ol>{history.map(job => <li key={job.jobId}><time>{new Date(job.at).toLocaleString("en-IN")}</time><span>{job.mode === "plain" ? "Plain Paper" : "Pre-printed paper"}</span><b>{({ ready: "Prepared", submitted: "Sent to printer", dialog_opened: "Print dialog opened", cancelled: "Cancelled", failed: "Failed" } as Record<string, string>)[job.status] || job.status}</b>{job.message && <small>{job.message}</small>}</li>)}</ol>
        </details>}
      </div>
      {settings && !settings.printing.configured ? <div className="bill-print-empty">Bill saved. Set up your bill paper before printing.<a href="#/settings" onClick={onClose}>Open Settings</a></div>
        : rendered ? <BillPreview rendered={rendered} title="Saved bill preview" />
        : <div className="bill-print-empty">{message || "Preparing bill..."}</div>}
      <footer><output role="status">{message}</output><button className="btn btn--primary" disabled={!rendered || busy} onClick={print}><Printer size={16} />{busy ? "Printing..." : history.length ? "Print again" : "Print"}</button></footer>
    </section>
  </div>, document.body);
}