import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type RefObject } from "react";
import { newCorrelation, runQuery, sendCommand } from "../ipc";
import { useSpeech } from "../hooks/useSpeech";
import { usePhoneVoice } from "../hooks/usePhoneVoice";
import type { SpokenCandidate, SpokenResult } from "../types";

// A name this close counts as exact; anything less is shown with a warning before it is added.
const EXACT = 0.95;

function describePlan(candidate: SpokenCandidate): string {
  const { plan } = candidate;
  const lines = plan.lines.map((line) => {
    const what = `${line.qty} ${line.unit}${line.qty === 1 ? "" : "s"}`;
    const batch = candidate.batches.find((b) => b.batchId === line.batchId);
    if (batch) return `${what} from batch ${batch.tail || batch.batchNo}`;
    return line.batchState === "unknown" ? `${what} from batch \u201c${line.batchHeard}\u201d (not on the shelf)` : what;
  });
  const parts = [lines.join(" + ")];
  if (plan.state === "short") parts.push(`only ${candidate.batches.reduce((s, b) => s + b.qty, 0)} on hand`);
  else if (plan.state === "choose") parts.push("batch to be chosen next");
  else if (plan.state === "unit_error" && plan.error) parts.push(plan.error);
  return parts.filter(Boolean).join(" \u00b7 ");
}

/** One line for a whole request — "dolo 650 ten strips 2411" — typed, or spoken by holding the mic.
 *  A typed exact brand goes on by itself. Anything spoken is shown first as "heard → understood" and
 *  waits for Enter, because a speech engine can be wrong with confidence; a name that is only close
 *  asks for an explicit "Yes, this one". What happens to the quantity and batch is decided by the
 *  counter from the candidate's plan. */
export function RequestLine({
  disabled,
  onChoose,
  onMessage,
  onCommand,
  inputRef,
  value,
  onValueChange,
  onFocus,
  onKeyDown,
  ariaLabel,
  ariaExpanded,
  ariaControls,
  ariaActivedescendant,
}: {
  disabled?: boolean;
  onChoose: (candidate: SpokenCandidate, result: SpokenResult) => void;
  onMessage: (text: string) => void;
  onCommand?: (heard: string, isSpoken: boolean) => boolean | Promise<boolean>;
  inputRef?: RefObject<HTMLInputElement>;
  value?: string;
  onValueChange?: (value: string) => void;
  onFocus?: () => void;
  onKeyDown?: (event: ReactKeyboardEvent<HTMLInputElement>) => boolean;
  ariaLabel?: string;
  ariaExpanded?: boolean;
  ariaControls?: string;
  ariaActivedescendant?: string;
}) {
  const [internalText, setInternalText] = useState("");
  const text = value !== undefined ? value : internalText;
  const setText = (next: string) => {
    setInternalText(next);
    onValueChange?.(next);
  };
  const [choices, setChoices] = useState<SpokenResult | null>(null);
  const [preview, setPreview] = useState<{ result: SpokenResult; candidate: SpokenCandidate } | null>(null);
  const busy = useRef(false);
  // What happened to the spoken request that is waiting for the pharmacist (task 12.2). Typed requests
  // are not measured. Stock-outs are not either: the request was understood, the shelf was empty.
  const spoken = useRef<{ id: string; heard: string; lang: string; at: number; suggestedId: string; close: boolean } | null>(null);

  function record(outcome: "added" | "cancelled" | "chose_other" | "not_found", productId = "") {
    const m = spoken.current;
    if (!m) return;
    spoken.current = null;
    void sendCommand({ name: "voice.recordOutcome", correlation: m.id, payload: {
      utteranceId: m.id, heard: m.heard, lang: m.lang, outcome, productId, suggestedId: m.suggestedId,
      close: m.close, ms: Date.now() - m.at } }).catch(() => undefined);
  }

  function abandon() {
    record("cancelled");
    setChoices(null);
    setPreview(null);
  }

  function choose(candidate: SpokenCandidate, result: SpokenResult) {
    if (!candidate.inStock) { onMessage(`${candidate.brand} is not on your rack`); return; }
    record(candidate.productId === spoken.current?.suggestedId ? "added" : "chose_other", candidate.productId);
    setChoices(null);
    setPreview(null);
    setText("");
    onChoose(candidate, result);
  }

  async function interpret(heard: string, isSpoken: boolean, phone?: { lang: string; alternatives: string[] }) {
    if (!heard || disabled) return;
    if (busy.current) {
      if (!phone) return;
      for (let i = 0; i < 40 && busy.current; i += 1) await new Promise((r) => setTimeout(r, 50));   // a phone's words wait their turn
      if (busy.current) return;
    }
    busy.current = true;
    if (isSpoken) {
      record("cancelled");                                        // an earlier request still waiting is dropped by this one
    }
    try {
      if (onCommand && await onCommand(heard, isSpoken)) {
        setChoices(null);
        setPreview(null);
        setText("");
        return;
      }
      if (isSpoken) {
        spoken.current = { id: `utt-${newCorrelation()}`, heard, lang: phone?.lang ?? speech.lang, at: Date.now(), suggestedId: "", close: false };
      }
      const alternatives = phone?.alternatives.length ? { alternatives: phone.alternatives } : {};
      const result = (await runQuery<SpokenResult>({ name: "inventory.interpretSpoken", params: { text: heard, ...alternatives } })).data;
      setPreview(null);
      if (spoken.current) {
        spoken.current.suggestedId = result.candidates[0]?.productId ?? "";
        spoken.current.close = result.decision === "add" && result.candidates[0].score < EXACT && !result.candidates[0].learned;
      }
      if (result.decision === "add") {
        if (isSpoken) setPreview({ result, candidate: result.candidates[0] });
        else choose(result.candidates[0], result);
      } else if (result.decision === "choose_product") { setChoices(result); onMessage("Which one?"); }
      else if (result.decision === "out_of_stock") { spoken.current = null; onMessage(`${result.candidates[0].brand} is not on your rack`); }
      else { record("not_found"); onMessage(`Nothing matches \u201c${heard}\u201d \u2014 say it again or type it`); }
    } catch {
      spoken.current = null;
      onMessage("Could not read that request");
    } finally {
      busy.current = false;
    }
  }

  const speech = useSpeech((heard) => { setText(heard); setChoices(null); void interpret(heard, true); });
  usePhoneVoice((words) => { setText(words.text); setChoices(null); void interpret(words.text, true, { lang: words.lang, alternatives: words.alternatives }); }, !disabled);

  // F9 is the headset-less hotkey: hold it to talk, let go to send.
  useEffect(() => {
    if (!speech.supported || disabled) return;
    const down = (event: KeyboardEvent) => { if (event.key === "F9" && !event.repeat) { event.preventDefault(); speech.start(); } };
    const up = (event: KeyboardEvent) => { if (event.key === "F9") { event.preventDefault(); speech.stop(); } };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => { window.removeEventListener("keydown", down); window.removeEventListener("keyup", up); };
  }, [speech.supported, speech.start, speech.stop, disabled]); // eslint-disable-line react-hooks/exhaustive-deps

  const close = preview ? preview.candidate.score < EXACT && !preview.candidate.learned : false;

  return (
    <div className="billing__request">
      <label className="billing__field billing__field--search billing__field--request">
        <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.2 4.2" /></svg>
        <span className="sr-only">Say or type a request</span>
        <input
          ref={inputRef}
          autoFocus={ Boolean(inputRef) }
          aria-label={ariaLabel ?? "Say or type a request"}
          role={ariaLabel ? "combobox" : undefined}
          aria-autocomplete={ariaLabel ? "list" : undefined}
          aria-expanded={ariaExpanded}
          aria-controls={ariaControls}
          aria-activedescendant={ariaActivedescendant}
          placeholder="Say it or type it — brand, salt, or “dolo 650 ten strips 2411”"
          value={speech.listening && speech.interim ? speech.interim : text}
          disabled={disabled}
          onFocus={onFocus}
          onChange={(event) => { setText(event.target.value); abandon(); }}
          onKeyDown={(event) => {
            if (event.key === "Enter" && preview) {
              event.preventDefault();
              if (!close) choose(preview.candidate, preview.result);
              return;
            }
            if (onKeyDown?.(event)) return;
            if (event.key === "Enter") {
              event.preventDefault();
              if (!preview) void interpret(text.trim(), false);
            } else if (event.key === "Escape") { abandon(); setText(""); }
          }}
        />
      </label>
      {speech.supported && (
        <span className="billing__voice">
          <button type="button" className={"billing__mic" + (speech.listening ? " billing__mic--on" : "")} disabled={disabled}
            aria-label={speech.listening ? "Listening - let go to send" : "Hold to talk"} aria-pressed={speech.listening}
            title="Hold to talk (or hold F9)"
            onPointerDown={(event) => { event.preventDefault(); speech.start(); }} onPointerUp={() => speech.stop()}
            onPointerLeave={() => { if (speech.listening) speech.stop(); }}>
            {speech.listening ? "Listening\u2026" : "Talk"}
          </button>
        </span>
      )}
      {preview && (
        <div className="billing__heard" role="group" aria-label="What was understood">
          <div>Heard &ldquo;{preview.result.heard}&rdquo;</div>
          <div>
            <b>{preview.candidate.brand}</b> {preview.candidate.strength} &middot; {describePlan(preview.candidate)}
            {preview.candidate.schedule === "h1" && <> &middot; <b>H1 - needs patient and prescriber</b></>}
          </div>
          {preview.candidate.learned && <div className="billing__heardnote">As you chose before for these words.</div>}
          {close && <div className="billing__heardwarn">Not an exact name &mdash; is this the one you meant?</div>}
          <div className="billing__heardacts">
            <button type="button" className="btn btn--sm btn--primary" onClick={() => choose(preview.candidate, preview.result)}>
              {close ? "Yes, this one" : "Add"}
            </button>
            <button type="button" className="btn btn--sm btn--ghost" onClick={() => { abandon(); setText(""); }}>Cancel</button>
          </div>
        </div>
      )}
      {choices && (
        <div className="billing__requestchoices" role="group" aria-label="Which medicine?">
          {choices.candidates.map((candidate) => (
            <button key={candidate.productId} type="button" disabled={!candidate.inStock} onClick={() => choose(candidate, choices)}>
              <b>{candidate.brand}</b><small>{candidate.molecule} {candidate.strength}{candidate.inStock ? "" : " · not on rack"}</small>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
