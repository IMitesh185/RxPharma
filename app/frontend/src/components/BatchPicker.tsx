import { useEffect, useRef, useState } from "react";
import { runQuery } from "../ipc";
import { stockLabel } from "../units";
import type { HeldBatch, SpokenBatchMatch } from "../types";

const MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** The last four characters of the batch number: all that tells two batches of a product apart. */
export function batchTail(batchNo: string): string {
  const key = batchNo.toUpperCase().replace(/[^A-Z0-9]/g, "");
  return key ? key.slice(-4) : batchNo;
}

function expLabel(exp: string): string {
  const [year, month] = (exp || "").split("-");
  return month ? `${MONTHS[Number(month)] || month} ${year}` : exp || "—";
}

/** Which batch is being sold. Offered whenever a medicine has more than one on the shelf.
 *  Nothing is pre-selected and no batch is ever chosen for the pharmacist: the stock
 *  count and the register must name the batch actually handed over. */
export function BatchPicker({ medId, title, batches, pack = 1, onPick, onCancel }: {
  medId: string;
  title: string;
  batches: HeldBatch[];
  pack?: number;
  onPick: (batch: HeldBatch) => void;
  onCancel: () => void;
}) {
  const [shown, setShown] = useState(batches);
  const [said, setSaid] = useState("");
  const [note, setNote] = useState("");
  const root = useRef<HTMLElement>(null);

  useEffect(() => { setShown(batches); setNote(""); setSaid(""); }, [batches]);
  useEffect(() => { root.current?.querySelector("button")?.focus(); }, [batches]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (event.key === "Escape") { event.preventDefault(); onCancel(); return; }
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      const index = Number(event.key) - 1;
      if (Number.isInteger(index) && index >= 0 && index < shown.length) { event.preventDefault(); onPick(shown[index]); }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shown, onPick, onCancel]);

  async function say() {
    const heard = said.trim();
    if (!heard) return;
    try {
      const match = (await runQuery<SpokenBatchMatch>({ name: "inventory.matchSpokenBatch", params: { medId, heard } })).data;
      if (match.reason === "unique" && match.batchId) {
        const batch = batches.find((candidate) => candidate.batchId === match.batchId);
        if (batch) { onPick(batch); return; }
      }
      if (match.reason === "ambiguous") {
        setShown(batches.filter((batch) => match.candidates.some((candidate) => candidate.batchId === batch.batchId)));
        setNote("More than one batch fits — tap the right one.");
      } else {
        setNote("No batch matches that — tap the right one.");
      }
    } catch {
      setNote("Could not check that — tap the right one.");
    }
  }

  async function showFinished() {
    try {
      const all = (await runQuery<HeldBatch[]>({ name: "inventory.getProductBatches",
        params: { medId, merge: true, includeEmpty: true } })).data;
      setShown(all);
      setNote("These include batches the record shows as finished. Selling one is allowed; the shelf will be flagged for a count.");
    } catch {
      setNote("Could not look for more batches.");
    }
  }

  return (
    <section className="billing__batchpick" aria-label={`Choose batch for ${title}`} ref={root}>
      <header><b>Which batch · {title}</b><button type="button" className="billing__batchcancel" onClick={onCancel}>Cancel</button></header>
      <div className="billing__batchbuttons">
        {shown.map((batch, index) => (
          <button key={batch.batchId} type="button" className="billing__batchbtn" onClick={() => onPick(batch)}>
            <kbd>{index + 1}</kbd>
            <span className="billing__batchtail">{batchTail(batch.batchNo)}</span>
            <span className="billing__batchmeta">
              exp {expLabel(batch.exp)} · {batch.empty ? "record shows none" : `${stockLabel(batch.qty, pack)} left`} · ₹{(batch.mrp / 100).toFixed(2)}
              {batch.provisional && <em className="billing__batchtag" title="Not yet checked against the goods"> · unverified</em>}
              {!!batch.reservedUnits && (
                <em className="billing__batchtag" title="A note only: you can still sell it">
                  {" "}· {stockLabel(batch.reservedUnits, pack)} set aside for {(batch.reservedFor ?? []).join(", ") || "a customer"}
                </em>
              )}
            </span>
            <span className="billing__batchfull">{batch.batchNo}</span>
          </button>
        ))}
      </div>
      <label className="billing__batchsay">
        <input aria-label="Say or type the batch" placeholder="or say the last digits, the MRP or the expiry — “eleven forty two”, “mrp thirty five”, “june 28”" value={said}
          onChange={(event) => setSaid(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); void say(); } }} />
      </label>
      <button type="button" className="billing__batchmore" onClick={() => { void showFinished(); }}>The batch in my hand is not here</button>
      {note && <output className="billing__batchnote">{note}</output>}
    </section>
  );
}
