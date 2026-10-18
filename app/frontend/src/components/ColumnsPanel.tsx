import { useEffect, useState } from "react";
import { mailboxColumns, setMailboxColumns, type ColumnsView } from "../ipc";

// Confirm what each column of a spreadsheet or CSV bill is. Shown when the columns could only be guessed,
// or on request. Saving remembers the choice for every later bill that has the same column headings.
export function ColumnsPanel({ fetchId, onDone, onCancel }: { fetchId: string; onDone: () => void; onCancel: () => void }) {
  const [view, setView] = useState<ColumnsView | null>(null);
  const [choice, setChoice] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    mailboxColumns(fetchId).then((v) => {
      if (!live) return;
      setView(v);
      setChoice(Object.fromEntries((v.columns ?? []).map((c) => [c.label, c.attr])));
    }).catch(() => { if (live) setView({ ok: false, reason: "unavailable" }); });
    return () => { live = false; };
  }, [fetchId]);

  async function apply(save: boolean) {
    setBusy(true);
    setError("");
    try {
      const r = await setMailboxColumns(fetchId, choice, save);
      if (r.ok) onDone();
      else setError(r.message || "The bill could not be read with those columns.");
    } catch {
      setError("The shop PC could not be reached.");
    } finally {
      setBusy(false);
    }
  }

  if (!view) return <div className="mail__pvempty">Looking at the columns&hellip;</div>;
  if (!view.ok) {
    return <div className="mail__pvempty">
      {view.reason === "not_a_table" ? "This bill has no columns to check (it is a PDF or a photo)." : "The columns could not be shown."}
      {" "}<button className="btn btn--sm btn--ghost" onClick={onCancel}>Close</button>
    </div>;
  }
  const guessed = (view.columns ?? []).some((c) => c.guessed);

  return (
    <section className="mail__cols" aria-label="Check the columns of this bill">
      <p className="mail__colshelp">
        Say what each column is. {guessed ? "Some were guessed. " : ""}Columns marked &ldquo;not used&rdquo; are ignored.
        The medicine and quantity columns are needed.
      </p>
      <div className="mail__colsbody">
        <table className="mail__pvtable">
          <thead>
            <tr>{view.columns?.map((c) => <th key={c.index}>{c.label}</th>)}</tr>
            <tr>
              {view.columns?.map((c) => (
                <th key={c.index}>
                  <select aria-label={`What is ${c.label}`} disabled={busy} value={choice[c.label] ?? ""}
                    onChange={(e) => setChoice((now) => ({ ...now, [c.label]: e.target.value }))}>
                    <option value="">not used</option>
                    {view.kinds?.map((k) => <option key={k.attr} value={k.attr}>{k.label}</option>)}
                  </select>
                  {c.guessed && <span className="mail__pend"> guessed</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {view.sample?.map((row, i) => (
              <tr key={i}>{view.columns?.map((c) => <td key={c.index}>{row[c.index] ?? ""}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
      {error && <div className="mail__msg" role="alert">{error}</div>}
      <div className="mail__colsfoot">
        <button className="btn btn--primary btn--sm" disabled={busy} onClick={() => apply(true)}>
          Save for bills like this and read again
        </button>
        <button className="btn btn--sm" disabled={busy} onClick={() => apply(false)}>Read this bill only</button>
        <button className="btn btn--sm btn--ghost" disabled={busy} onClick={onCancel}>Cancel</button>
      </div>
    </section>
  );
}
