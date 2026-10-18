import { useEffect, useRef } from "react";
import { stockLabel } from "../units";
import { batchTail } from "./BatchPicker";
import type { HeldBatch } from "../types";

/** A named batch holds less than was asked. The shortfall is never filled from another batch
 *  on its own: the pharmacist says which batch the rest comes from, sells only what is held,
 *  or says the record is short (the sale stands and the shelf is flagged for a count). */
export function ShortfallPrompt({ brand, pack, short, others, onSplit, onSellHeld, onSellAnyway, onCancel }: {
  brand: string;
  pack: number;
  short: { batchNo: string; heldBase: number; askedBase: number };
  others: HeldBatch[];
  onSplit: (batch: HeldBatch) => void;
  onSellHeld: () => void;
  onSellAnyway: () => void;
  onCancel: () => void;
}) {
  const root = useRef<HTMLElement>(null);
  const missing = short.askedBase - short.heldBase;
  const enough = others.filter((batch) => batch.qty >= missing);

  useEffect(() => { root.current?.querySelector("button")?.focus(); }, []);
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") { event.preventDefault(); onCancel(); return; }
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      const index = Number(event.key) - 1;
      if (Number.isInteger(index) && index >= 0 && index < enough.length) { event.preventDefault(); onSplit(enough[index]); }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enough, onSplit, onCancel]);

  return (
    <section className="billing__batchpick billing__shortfall" aria-label={`Not enough in batch for ${brand}`} ref={root}>
      <header>
        <b>{brand} · batch {batchTail(short.batchNo)} holds {stockLabel(short.heldBase, pack)}, you asked for {stockLabel(short.askedBase, pack)}</b>
        <button type="button" className="billing__batchcancel" onClick={onCancel}>Cancel</button>
      </header>
      <p className="billing__shortfalltext">The other {stockLabel(missing, pack)} come from which batch?</p>
      <div className="billing__batchbuttons">
        {enough.map((batch, index) => (
          <button key={batch.batchId} type="button" className="billing__batchbtn" onClick={() => onSplit(batch)}>
            <kbd>{index + 1}</kbd>
            <span className="billing__batchtail">{batchTail(batch.batchNo)}</span>
            <span className="billing__batchmeta">{stockLabel(batch.qty, pack)} left · take {stockLabel(missing, pack)}</span>
            <span className="billing__batchfull">{batch.batchNo}</span>
          </button>
        ))}
        {enough.length === 0 && <p className="billing__shortfalltext">No other batch holds {stockLabel(missing, pack)}.</p>}
      </div>
      <div className="billing__shortfallactions">
        {short.heldBase > 0 && <button type="button" onClick={onSellHeld}>Sell only {stockLabel(short.heldBase, pack)}</button>}
        <button type="button" onClick={onSellAnyway} title="The sale goes through and the shelf is flagged to be counted">
          My record is short — sell all {stockLabel(short.askedBase, pack)} from {batchTail(short.batchNo)}
        </button>
      </div>
    </section>
  );
}
