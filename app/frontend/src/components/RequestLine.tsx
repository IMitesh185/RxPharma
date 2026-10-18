import { useState } from "react";
import { runQuery } from "../ipc";
import type { SpokenCandidate, SpokenResult } from "../types";

/** One line for a whole request — "dolo 650 ten strips 2411" — typed today, a voice transcript later.
 *  Only an exact brand goes on by itself; anything less certain is shown as choices. What happens to
 *  the quantity and the batch is decided by the counter from the candidate's plan. */
export function RequestLine({ disabled, onChoose, onMessage }: {
  disabled?: boolean;
  onChoose: (candidate: SpokenCandidate, result: SpokenResult) => void;
  onMessage: (text: string) => void;
}) {
  const [text, setText] = useState("");
  const [choices, setChoices] = useState<SpokenResult | null>(null);

  function choose(candidate: SpokenCandidate, result: SpokenResult) {
    if (!candidate.inStock) { onMessage(`${candidate.brand} is not on your rack`); return; }
    setChoices(null);
    setText("");
    onChoose(candidate, result);
  }

  async function submit() {
    const heard = text.trim();
    if (!heard || disabled) return;
    try {
      const result = (await runQuery<SpokenResult>({ name: "inventory.interpretSpoken", params: { text: heard } })).data;
      if (result.decision === "add") choose(result.candidates[0], result);
      else if (result.decision === "choose_product") { setChoices(result); onMessage("Which one?"); }
      else if (result.decision === "out_of_stock") onMessage(`${result.candidates[0].brand} is not on your rack`);
      else onMessage(`Nothing in stock matches “${heard}”`);
    } catch {
      onMessage("Could not read that request");
    }
  }

  return (
    <div className="billing__request">
      <label className="billing__field billing__field--request">
        <input aria-label="Say or type a request" placeholder="say it — “dolo 650 ten strips 2411”" value={text} disabled={disabled}
          onChange={(event) => { setText(event.target.value); setChoices(null); }}
          onKeyDown={(event) => {
            if (event.key === "Enter") { event.preventDefault(); void submit(); }
            else if (event.key === "Escape") { setChoices(null); setText(""); }
          }} />
      </label>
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
