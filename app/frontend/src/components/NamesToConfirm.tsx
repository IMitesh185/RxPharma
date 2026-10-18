import { useCallback, useEffect, useState } from "react";
import { newCorrelation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { UnmatchedName } from "../types";

const FORMS = ["tablet", "capsule", "syrup", "injection", "ointment", "cream", "gel", "lotion", "drops", "powder", "sachet", "spray"];
const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return r.message || r.code;
  }
  return String(e);
}

type Draft = { brand: string; molecule: string; strength: string; form: string; pack: string; schedule: string };

/** Medicine names that turned up on bills or in customers' orders and are not in the list yet. Each one is the pharmacist's
 *  to settle: add it as a new medicine (the draft is read from the name and is theirs to correct), say it is an existing
 *  medicine spelt differently, or say it is not a medicine at all. Once settled the spelling is remembered, so the next bill
 *  that uses it needs no question, and whatever was waiting on it is filled in. A close match is only ever a suggestion. */
export function NamesToConfirm() {
  const [rows, setRows] = useState<UnmatchedName[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);

  const load = useCallback(async () => {
    try { setRows((await runQuery<UnmatchedName[]>({ name: "ledger.getUnmatchedNames", params: {} })).data); setError(""); }
    catch (e) { setError(describe(e)); }
    setLoaded(true);
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function settle(row: UnmatchedName, payload: Record<string, unknown>, done: string) {
    try {
      const first = await sendCommand({ name: "catalogue.confirmName", payload: { name: row.name, ...payload }, correlation: newCorrelation() });
      // a brand new medicine can only be filled into the waiting bills and orders once it exists
      if (first.result.bindWaiting) await sendCommand({ name: "catalogue.bindWaiting", payload: { name: row.name }, correlation: newCorrelation() });
      setNote(done);
      setOpen(null);
      setDraft(null);
      await load();
    } catch (e) {
      setNote("");
      setError(describe(e));
    }
  }

  function openNew(row: UnmatchedName) {
    setOpen(row.name);
    setDraft({ brand: "", molecule: "", strength: "", form: "", pack: "", schedule: "otc", ...(row.draft ?? {}) });
  }

  return (
    <div>
      <p className="trail__note">Medicines named on bills or asked for by customers that are not in your list yet. Settle each one: add it, say it is one you already have, or say it is not a medicine.</p>
      {error && <div className="trail__err" role="alert">{error}</div>}
      {note && <div className="trail__review" role="status">{note}</div>}
      {loaded && !error && rows.length === 0 && <div className="trail__empty">Every medicine on your bills is in your list.</div>}
      <ul className="names">
        {rows.map((r) => (
          <li key={r.name} className="names__card">
            <div className="names__head">
              <b>{r.name}</b>
              <small>
                {r.bills > 0 && `${r.bills} bill${r.bills === 1 ? "" : "s"}`}{r.bills > 0 && (r.orders ?? 0) > 0 && " \u00b7 "}
                {(r.orders ?? 0) > 0 && `${r.orders} customer order${r.orders === 1 ? "" : "s"}`}
                {(r.distributors?.length ? r.distributors : r.distributor ? [r.distributor] : []).length > 0 && ` \u00b7 ${(r.distributors?.length ? r.distributors : [r.distributor]).join(", ")}`}
                {r.mfr ? ` \u00b7 ` : ""}{r.mfr ? <span>{r.mfr}</span> : null}
                {r.lastMrp > 0 && ` \u00b7 MRP ${money(r.lastMrp)}`}{r.lastSeen ? ` \u00b7 last ${r.lastSeen.slice(0, 10)}` : ""}
              </small>
            </div>
            {(r.suggestions ?? []).length > 0 && (
              <div className="names__maybe">Might be one you have:
                {(r.suggestions ?? []).map((s) => (
                  <button key={s.productId} className="btn btn--sm" aria-label={`${r.name} is the same as ${s.brand}`}
                    onClick={() => void settle(r, { action: "same", productId: s.productId }, `${r.name} will now be read as ${s.brand}.`)}>
                    Same as {s.brand}{s.strength ? ` \u00b7 ${s.strength}` : ""}
                  </button>
                ))}
              </div>
            )}
            {open === r.name && draft ? (
              <div className="names__form" role="group" aria-label={`New medicine ${r.name}`}>
                <label>Name<input aria-label="Brand" value={draft.brand} onChange={(e) => setDraft({ ...draft, brand: e.target.value })} /></label>
                <label>Strength<input aria-label="Strength" value={draft.strength} placeholder="e.g. 500mg" onChange={(e) => setDraft({ ...draft, strength: e.target.value })} /></label>
                <label>Form
                  <select aria-label="Form" value={draft.form} onChange={(e) => setDraft({ ...draft, form: e.target.value })}>
                    <option value="">choose</option>{FORMS.map((f) => <option key={f} value={f}>{f}</option>)}
                  </select>
                </label>
                <label>Pack<input aria-label="Pack" value={draft.pack} placeholder="e.g. 10s" onChange={(e) => setDraft({ ...draft, pack: e.target.value })} /></label>
                <label>Contains<input aria-label="Molecule" value={draft.molecule} placeholder="the salt, optional" onChange={(e) => setDraft({ ...draft, molecule: e.target.value })} /></label>
                <label>Schedule
                  <select aria-label="Schedule" value={draft.schedule} onChange={(e) => setDraft({ ...draft, schedule: e.target.value })}>
                    <option value="otc">ordinary</option><option value="h1">H1 (register)</option>
                  </select>
                </label>
                <span className="names__acts">
                  <button className="btn btn--sm btn--primary" disabled={!draft.brand.trim() || !draft.strength.trim() || !draft.form}
                    onClick={() => void settle(r, { action: "new", ...draft }, `${draft.brand.trim()} added to your list.`)}>Add to my list</button>
                  <button className="btn btn--sm btn--ghost" onClick={() => { setOpen(null); setDraft(null); }}>Cancel</button>
                </span>
              </div>
            ) : (
              <div className="names__acts">
                <button className="btn btn--sm btn--primary" aria-label={`Add ${r.name} as a new medicine`} onClick={() => openNew(r)}>Add as a new medicine</button>
                <button className="btn btn--sm btn--ghost" aria-label={`${r.name} is not a medicine`}
                  onClick={() => void settle(r, { action: "ignore" }, `${r.name} will not be listed again.`)}>Not a medicine</button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
