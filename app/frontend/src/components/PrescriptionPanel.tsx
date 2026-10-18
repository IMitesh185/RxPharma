import { useEffect, useState } from "react";
import { runQuery } from "../ipc";
import { stockLabel } from "../units";
import type { MedView, RxLedgerEntry, RxLedgerItem } from "../types";

export type RxDraft = { qty: number; unit: "strip" | "tab" | "unit"; issuedOn: string };
/** What the pharmacist chose for this dispensing: nothing (the default), an earlier prescription, or a new one. */
export type RxChoice = { prescriptionId: string | null; draft: RxDraft | null };
export const NO_RX: RxChoice = { prescriptionId: null, draft: null };

const shortDate = (iso: string) => (iso ? iso.slice(0, 10) : "");

export function describeRxItem(item: RxLedgerItem): string {
  const pack = item.packSize;
  const parts = [`prescribed ${stockLabel(item.prescribed, pack)}`];
  parts.push(item.sold > 0
    ? `sold so far ${stockLabel(item.sold, pack)} (${item.fills.filter((f) => f.status === "settled").map((f) => `bill ${f.billNo}${f.at ? ", " + shortDate(f.at) : ""}`).join("; ")})`
    : "nothing sold yet");
  if (item.inOpenBills > 0) parts.push(`${stockLabel(item.inOpenBills, pack)} on a bill still open`);
  parts.push(item.remaining > 0 ? `${stockLabel(item.remaining, pack)} left` : item.overFilled ? "MORE than prescribed has already been sold" : "all of it has been sold");
  return parts.join(" \u00b7 ");
}

/** Shown when an H1 medicine is being dispensed: what this patient's earlier prescriptions for it say, and how much of each
 *  has already been sold. The pharmacist can dispense against one, record a new one, or neither (the default). Nothing is
 *  chosen for them and nothing is refused - the quantity left is information, not a limit. */
export function PrescriptionPanel({ patient, med, choice, onChoice }: {
  patient: string;
  med: MedView;
  choice: RxChoice;
  onChoice: (choice: RxChoice) => void;
}) {
  const [found, setFound] = useState<RxLedgerEntry[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    const name = patient.trim();
    if (name.length < 2) { setFound([]); return; }
    let live = true;
    const timer = window.setTimeout(() => {
      runQuery<RxLedgerEntry[]>({ name: "prescription.getLedger", params: { patient: name, medId: med.productId } })
        .then((r) => { if (live) { setFound(Array.isArray(r.data) ? r.data : []); setError(""); } })
        .catch(() => { if (live) setError("Could not look up earlier prescriptions."); });
    }, 250);
    return () => { live = false; window.clearTimeout(timer); };
  }, [patient, med.productId]);

  const today = new Date().toISOString().slice(0, 10);
  const draft = choice.draft;

  return (
    <fieldset className="rx" aria-label="Prescription">
      <legend>Prescription <small>optional</small></legend>
      {error && <div className="rx__err" role="alert">{error}</div>}
      {found.length > 0 && <div className="rx__earlier">Earlier prescriptions for {patient.trim()}:</div>}
      {found.map((rx) => {
        const item = rx.items.find((i) => i.medId === med.productId) ?? rx.items[0];
        return (
          <label key={rx.prescriptionId} className={"rx__card" + (choice.prescriptionId === rx.prescriptionId ? " rx__card--on" : "")}>
            <input type="radio" name="rx-choice" checked={choice.prescriptionId === rx.prescriptionId}
              onChange={() => onChoice({ prescriptionId: rx.prescriptionId, draft: null })} />
            <span>
              <b>{rx.prescriber || "Prescriber not noted"}</b>{rx.issuedOn ? ` \u00b7 ${rx.issuedOn}` : ""}{rx.hasPhoto ? " \u00b7 photo kept" : ""}
              <small className={item.overFilled ? "rx__warn" : ""}>{describeRxItem(item)}</small>
            </span>
          </label>
        );
      })}
      <label className="rx__card">
        <input type="radio" name="rx-choice" checked={!choice.prescriptionId && !draft} onChange={() => onChoice(NO_RX)} />
        <span>Not against any of these</span>
      </label>
      <label className="rx__card">
        <input type="radio" name="rx-choice" checked={!!draft}
          onChange={() => onChoice({ prescriptionId: null, draft: { qty: 1, unit: med.packSize > 1 ? "strip" : "unit", issuedOn: today } })} />
        <span>Record this as a new prescription</span>
      </label>
      {draft && (
        <div className="rx__draft">
          <label>Prescribed
            <input type="number" min={1} aria-label="Quantity prescribed" value={draft.qty}
              onChange={(e) => onChoice({ prescriptionId: null, draft: { ...draft, qty: Math.max(1, Number(e.target.value) || 1) } })} />
          </label>
          <select aria-label="Unit prescribed" value={draft.unit}
            onChange={(e) => onChoice({ prescriptionId: null, draft: { ...draft, unit: e.target.value as RxDraft["unit"] } })}>
            {med.packSize > 1 ? <><option value="strip">strips</option><option value="tab">tablets</option></> : <option value="unit">units</option>}
          </select>
          <label>Written on
            <input type="date" aria-label="Prescription date" value={draft.issuedOn} max={today}
              onChange={(e) => onChoice({ prescriptionId: null, draft: { ...draft, issuedOn: e.target.value } })} />
          </label>
        </div>
      )}
    </fieldset>
  );
}
