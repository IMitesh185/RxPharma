import { useRef, useState } from "react";
import { runQuery } from "../ipc";
import { useSpeech } from "../hooks/useSpeech";
import type { SpokenCandidate, SpokenResult } from "../types";

// A name this close counts as exact; anything less asks "is this the one you meant?" first.
const EXACT = 0.95;

/** How much was asked for, in base units, whatever way it was said ("ten strips", "20 tablets", a bare number).
 *  A bare number is strips, as everywhere in Buying. Null when the quantity cannot be read. */
export function orderedUnits(candidate: SpokenCandidate): number | null {
  const lines = candidate.plan.lines;
  if (!lines.length || lines.some((l) => l.error)) return null;
  const total = lines.reduce((sum, l) => sum + l.base, 0);
  return total > 0 ? total : null;
}

function describe(candidate: SpokenCandidate, units: number): string {
  const pack = Math.max(candidate.packSize, 1);
  if (pack === 1) return `${units} ${units === 1 ? "unit" : "units"} of ${candidate.brand} ${candidate.strength}`;
  const strips = Math.ceil(units / pack);
  const loose = units % pack !== 0 ? ` (${units} tablets)` : "";
  return `${strips} strip${strips === 1 ? "" : "s"} of ${candidate.brand} ${candidate.strength}${loose}`;
}

/** One line to order something: "azithral 500 ten strips", typed or spoken. The same interpreter as the counter reads
 *  it, so "dolo 650" is the strength and "dolo 2" is the quantity. Nothing is added until it is confirmed, and a name
 *  that is only close asks first. A medicine that is out of stock is the usual thing to order, so that is not an error. */
export function OrderLine({ onAdd, onMessage }: {
  onAdd: (candidate: SpokenCandidate, units: number) => Promise<void> | void;
  onMessage: (text: string) => void;
}) {
  const [text, setText] = useState("");
  const [choices, setChoices] = useState<SpokenResult | null>(null);
  const [pending, setPending] = useState<{ candidate: SpokenCandidate; units: number; heard: string } | null>(null);
  const busy = useRef(false);

  async function interpret(heard: string) {
    if (!heard || busy.current) return;
    busy.current = true;
    try {
      const result = (await runQuery<SpokenResult>({ name: "inventory.interpretSpoken", params: { text: heard } })).data;
      setPending(null);
      setChoices(null);
      if (result.decision === "no_match" || !result.candidates.length) {
        onMessage(`Nothing matches \u201c${heard}\u201d \u2014 say it again or type it`);
      } else if (result.decision === "choose_product") {
        setChoices(result);
        onMessage("Which one?");
      } else {
        propose(result.candidates[0], heard);
      }
    } catch {
      onMessage("Could not read that line");
    } finally {
      busy.current = false;
    }
  }

  function propose(candidate: SpokenCandidate, heard: string) {
    const units = orderedUnits(candidate);
    if (units === null) { onMessage(candidate.plan.error || "Say how many strips"); return; }
    setChoices(null);
    setPending({ candidate, units, heard });
  }

  async function confirm() {
    if (!pending) return;
    const { candidate, units } = pending;
    setPending(null);
    setText("");
    await onAdd(candidate, units);
  }

  const speech = useSpeech((heard) => { setText(heard); void interpret(heard); });
  const close = pending ? pending.candidate.score < EXACT : false;

  return (
    <div className="buy__orderline">
      <label className="buy__search">
        <span aria-hidden="true">&#127908;</span>
        <input aria-label="Say or type an order line" placeholder="order by voice — “azithral 500 ten strips”"
          value={speech.listening && speech.interim ? speech.interim : text}
          onChange={(event) => { setText(event.target.value); setPending(null); setChoices(null); }}
          onKeyDown={(event) => {
            if (event.key === "Enter") { event.preventDefault(); if (pending && !close) void confirm(); else if (!pending) void interpret(text.trim()); }
            else if (event.key === "Escape") { setPending(null); setChoices(null); setText(""); }
          }} />
      </label>
      {speech.supported && (
        <button type="button" className={"billing__mic" + (speech.listening ? " billing__mic--on" : "")}
          aria-label={speech.listening ? "Listening - let go to send" : "Hold to talk"} aria-pressed={speech.listening}
          onPointerDown={(event) => { event.preventDefault(); speech.start(); }} onPointerUp={() => speech.stop()}
          onPointerLeave={() => { if (speech.listening) speech.stop(); }}>
          {speech.listening ? "Listening\u2026" : "Talk"}
        </button>
      )}
      {speech.error && <div className="billing__voiceerr" role="alert">{speech.error}</div>}
      {pending && (
        <div className="billing__heard" role="group" aria-label="What was understood">
          <div>Heard &ldquo;{pending.heard}&rdquo;</div>
          <div>Add to today&rsquo;s list: <b>{describe(pending.candidate, pending.units)}</b></div>
          {close && <div className="billing__heardwarn">Not an exact name &mdash; is this the one you meant?</div>}
          <div className="billing__heardacts">
            <button type="button" className="btn btn--sm btn--primary" onClick={() => void confirm()}>{close ? "Yes, this one" : "Add to list"}</button>
            <button type="button" className="btn btn--sm btn--ghost" onClick={() => { setPending(null); setText(""); }}>Cancel</button>
          </div>
        </div>
      )}
      {choices && (
        <div className="billing__requestchoices" role="group" aria-label="Which medicine?">
          {choices.candidates.map((candidate) => (
            <button key={candidate.productId} type="button" onClick={() => propose(candidate, choices.heard)}>
              <b>{candidate.brand}</b><small>{candidate.molecule} {candidate.strength}</small>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
