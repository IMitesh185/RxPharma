import { useEffect, useState } from "react";
import { Printer, RefreshCw } from "lucide-react";
import { runQuery } from "../ipc";
import { printError, type SavedBillSummary } from "../printing";
import { BillPrintDialog } from "../components/BillPrintDialog";
import "./Bills.css";

export function Bills() {
  const [search, setSearch] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [rows, setRows] = useState<SavedBillSummary[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(() => {
      runQuery<SavedBillSummary[]>({ name: "printing.listBills", params: { search, from: from || undefined, to: to || undefined, limit: 200 } })
        .then(response => { if (!cancelled) { setRows(response.data); setError(""); } })
        .catch(caught => { if (!cancelled) setError(printError(caught)); })
        .finally(() => { if (!cancelled) setLoading(false); });
    }, 150);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [search, from, to, refresh]);
  return <section className="saved-bills">
    <header><h1>Bills</h1><button className="btn" title="Refresh bills" aria-label="Refresh bills" onClick={() => setRefresh(value => value + 1)}><RefreshCw size={16} /></button></header>
    <div className="saved-bills-filters"><label>Bill number / customer<input value={search} onChange={event => setSearch(event.target.value)} /></label><label>From<input type="date" value={from} onChange={event => setFrom(event.target.value)} /></label><label>To<input type="date" value={to} onChange={event => setTo(event.target.value)} /></label></div>
    {error && <p role="alert">{error}</p>}
    <div className="saved-bills-table"><table><thead><tr><th>Bill number</th><th>Date / time</th><th>Customer</th><th className="ta-right">Amount</th><th /></tr></thead><tbody>
      {rows.map(bill => <tr key={bill.saleId}><td><button className="linklike" onClick={() => setSelected(bill.saleId)}>{bill.billNo}</button></td><td>{new Date(bill.issuedAt).toLocaleString("en-IN")}</td><td>{bill.customerName || "Walk-in"}</td><td className="ta-right">₹{(bill.total / 100).toFixed(2)}</td><td><button className="btn btn--sm" onClick={() => setSelected(bill.saleId)}><Printer size={15} />View / print</button></td></tr>)}
      {rows.length === 0 && <tr><td colSpan={5}>{loading ? "Loading bills..." : "No saved bills found."}</td></tr>}
    </tbody></table></div>
    <footer>{rows.length} bill{rows.length === 1 ? "" : "s"}{rows.length === 200 ? " · Narrow the search for older bills" : ""}</footer>
    {selected && <BillPrintDialog saleId={selected} onClose={() => setSelected(null)} />}
  </section>;
}