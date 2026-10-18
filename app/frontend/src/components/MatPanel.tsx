import { useCallback, useEffect, useRef, useState } from "react";
import { getMat, matLayoutPdfUrl, matLayouts } from "../ipc";
import type { InvoiceLineView, MatLayout, MatView, ScanView, Slot } from "../types";

// The layouts the server prints today, used only if the list cannot be fetched.
const FALLBACK_LAYOUTS: MatLayout[] = [
  { name: "a4-6", label: "A4 - 6 strips", slots: 6, widthMm: 297, heightMm: 210, cols: 3, rows: 2 },
  { name: "a3-20", label: "A3 - 20 strips", slots: 20, widthMm: 420, heightMm: 297, cols: 5, rows: 4 },
];

export function PrintMatLinks({ layouts }: { layouts: MatLayout[] }) {
  return <span className="mat__print">
    {layouts.map((layout) => <a key={layout.name} href={matLayoutPdfUrl(layout.name)} target="_blank" rel="noreferrer"
      aria-label={`Print mat ${layout.label}`}>Print mat ({layout.label})</a>)}
  </span>;
}

export function useMatLayouts(): MatLayout[] {
  const [layouts, setLayouts] = useState<MatLayout[]>([]);
  useEffect(() => {
    let live = true;
    matLayouts().then((list) => { if (live) setLayouts(list); }).catch(() => { if (live) setLayouts(FALLBACK_LAYOUTS); });
    return () => { live = false; };
  }, []);
  return layouts;
}

type Chip = { text: string; tone: string };

/** One word for what the slot is, in the order that matters: what the person has
 *  already decided, then whether it was read at all, then how it matched the bill. */
export function slotChip(slot: Slot): Chip {
  if (slot.status === "confirmed") return { text: "Used", tone: "done" };
  if (slot.status === "discarded") return { text: "Discarded", tone: "discarded" };
  if (slot.state === "pending") return { text: "Pending", tone: "pending" };
  if (slot.state === "empty") return { text: "Empty", tone: "empty" };
  if (slot.state === "unreadable") return { text: "Unread", tone: "unread" };
  switch (slot.verdict) {
    case "match": return { text: "\u2713 Matched", tone: "match" };
    case "check": return { text: "Check", tone: "check" };
    case "not_on_bill": return { text: "Not on bill", tone: "not_on_bill" };
    case "ambiguous": return { text: "Ambiguous", tone: "ambiguous" };
    case "unmatched": return { text: "Not recognised", tone: "unmatched" };
    default: return { text: "Unread", tone: "unread" };
  }
}

const FLAG_TEXT: Record<string, string> = {
  batch_differs: "batch differs from the bill", expiry_differs: "expiry differs from the bill",
  mrp_differs: "MRP differs from the bill", expired: "expired", line_unlinked: "bill line not linked to a medicine",
  batch_unread: "batch not read", expiry_unread: "expiry not read",
};

/** The slot as the screen's scan list knows it, so the same confirm/discard paths serve both. */
function scanOf(slot: Slot, scans: ScanView[]): ScanView {
  return scans.find((s) => s.scanId === slot.scanId) ?? {
    scanId: slot.scanId, lineId: slot.lineId, deviceId: "", status: "proposed",
    verdict: slot.verdict === "match" || slot.verdict === "check" || slot.verdict === "ambiguous" || slot.verdict === "not_on_bill"
      ? slot.verdict : "unread",
    reason: slot.reason, flags: slot.flags, choices: [], elsewhere: null, medName: slot.medName,
    batchNo: slot.batchNo, exp: slot.exp, mrp: 0, confirmed: null, at: "",
  };
}

/** The last mat the phone photographed: every slot with what was read and how it
 *  fits the bill. Nothing is used until the person says so, and anything short of
 *  a clean match needs the batch and its line chosen explicitly. */
export function MatPanel({ matId, refreshKey, lines, scans, busy, onUse, onDiscard }: {
  matId: string;
  refreshKey: number;
  lines: InvoiceLineView[];
  scans: ScanView[];
  busy: boolean;
  onUse: (scan: ScanView, lineId: string) => Promise<void>;
  onDiscard: (scan: ScanView) => Promise<void>;
}) {
  const layouts = useMatLayouts();
  const [mat, setMat] = useState<MatView | null>(null);
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState<Record<number, number>>({});
  const [review, setReview] = useState<number | null>(null);
  const [lineFor, setLineFor] = useState<Record<number, string>>({});
  const current = useRef(matId);
  current.current = matId;

  const refresh = useCallback(async () => {
    if (!matId) return;
    try {
      const next = await getMat(matId);
      if (current.current !== matId) return;
      setMat(next);
      setError("");
      // A slot the phone sent again (its attempt went up) is no longer being waited for.
      setWaiting((now) => {
        const left = { ...now };
        for (const slot of next.slots) if (left[slot.slot] !== undefined && slot.attempt > left[slot.slot]) delete left[slot.slot];
        return Object.keys(left).length === Object.keys(now).length ? now : left;
      });
    } catch (e) {
      setError(e && typeof e === "object" && "message" in e ? String((e as { message: unknown }).message) : "The mat could not be loaded.");
    }
  }, [matId]);

  useEffect(() => { setMat(null); setWaiting({}); setReview(null); }, [matId]);
  useEffect(() => { void refresh(); }, [refresh, refreshKey]);
  useEffect(() => {
    if (!matId || (mat && mat.state !== "reading" && Object.keys(waiting).length === 0)) return;
    const timer = setInterval(() => { void refresh(); }, 3000);
    return () => clearInterval(timer);
  }, [matId, mat, waiting, refresh]);

  const layout = layouts.find((l) => l.name === mat?.layout);
  const cols = layout?.cols ?? (mat && mat.slots.length > 6 ? 5 : 3);

  async function confirm(slot: Slot, lineId: string) {
    await onUse(scanOf(slot, scans), lineId);
    setReview(null);
    await refresh();
  }

  async function discard(slot: Slot) {
    await onDiscard(scanOf(slot, scans));
    await refresh();
  }

  function rescan(slot: Slot) {
    setWaiting((now) => ({ ...now, [slot.slot]: slot.attempt }));
    setReview(null);
  }

  return <section className="mat" aria-label="Mat scan">
    <div className="mat__head">
      <b>Mat scan</b>
      {mat && <span className="mat__sum">{mat.summary.matched} matched &middot; {mat.summary.check} to check &middot; {mat.summary.unmatched} not on bill
        &middot; {mat.summary.empty} empty{mat.state === "reading" ? " \u00b7 reading\u2026" : ""}</span>}
      <PrintMatLinks layouts={layouts} />
    </div>
    {!matId && <p className="muted">Lay the strips on a printed mat, then on the phone choose <b>Mat &gt; Scan mat</b>.</p>}
    {error && <p role="alert" className="mat__err">{error}</p>}
    {mat?.warnings.map((w) => <p key={w} className="mat__warn">{w}</p>)}
    {mat && <ul className="mat__grid" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
      {mat.slots.map((slot) => {
        const chip = slotChip(slot);
        const waitingNow = waiting[slot.slot] !== undefined;
        const open = slot.status === "proposed" && Boolean(slot.scanId) && slot.state === "read";
        const canUse = open && Boolean(slot.batchNo) && Boolean(slot.exp) && slot.verdict !== "unread" && slot.verdict !== "unmatched" && slot.verdict !== "";
        const line = lines.find((l) => l.lineId === slot.lineId);
        const known = scanOf(slot, scans);
        const choices = known.choices.length ? lines.filter((l) => known.choices.includes(l.lineId)) : lines;
        const chosen = lineFor[slot.slot] ?? slot.lineId ?? "";
        return <li key={slot.slot} role="group" aria-label={`Slot ${slot.slot}`}
          className={`mat__slot mat__slot--${chip.tone}${waitingNow ? " mat__slot--waiting" : ""}`}>
          <div className="mat__slothd">
            <span className="mat__n">{slot.slot}</span>
            <span className={`mat__chip mat__chip--${chip.tone}`}>{chip.text}</span>
            {slot.duplicateOf != null && <span className="mat__chip mat__chip--dup">Same as slot {slot.duplicateOf}</span>}
            {slot.attempt > 1 && <span className="mat__try">try {slot.attempt}</span>}
          </div>
          {slot.state === "read" && <div className="mat__what">
            {slot.medName && <b>{slot.medName}</b>}
            {slot.batchNo && <span> batch {slot.batchNo}</span>}
            {slot.exp && <span> &middot; exp {slot.exp}</span>}
            {slot.verdict === "match" && line && <div className="mat__line">bill line: {line.medName} &middot; {line.batchNo}</div>}
            {slot.verdict !== "match" && slot.reason && <div className="mat__reason">{slot.reason}</div>}
          </div>}
          {waitingNow && <div className="mat__wait" role="status">
            On the phone choose <b>Mat &gt; Rescan slot {slot.slot}</b> &mdash; waiting for it.
          </div>}
          <div className="mat__acts">
            {canUse && <button className="btn btn--sm btn--primary" disabled={busy} aria-label={`Confirm slot ${slot.slot}`}
              onClick={() => slot.verdict === "match" && slot.lineId ? void confirm(slot, slot.lineId) : setReview(review === slot.slot ? null : slot.slot)}>
              Confirm</button>}
            {open && <button className="btn btn--sm btn--ghost" disabled={busy} aria-label={`Discard slot ${slot.slot}`}
              onClick={() => void discard(slot)}>Discard</button>}
            {slot.state !== "pending" && <button className="btn btn--sm btn--ghost" disabled={busy} aria-label={`Rescan slot ${slot.slot}`}
              onClick={() => rescan(slot)}>Rescan slot {slot.slot}</button>}
          </div>
          {review === slot.slot && canUse && <div className="mat__review">
            <div>
              Slot {slot.slot} read <b>{slot.batchNo}</b> &middot; exp {slot.exp}
              {slot.flags.length > 0 && <> &mdash; {slot.flags.map((f) => FLAG_TEXT[f] || f).join(", ")}</>}
            </div>
            <select aria-label={`Line for slot ${slot.slot}`} value={chosen}
              onChange={(e) => setLineFor({ ...lineFor, [slot.slot]: e.target.value })}>
              <option value="">Choose the line&hellip;</option>
              {choices.map((l) => <option key={l.lineId} value={l.lineId}>{l.medName} &middot; {l.batchNo || "no batch"}</option>)}
            </select>
            <button className="btn btn--sm" disabled={busy || !chosen} aria-label={`Use batch ${slot.batchNo} for slot ${slot.slot}`}
              onClick={() => void confirm(slot, chosen)}>Use batch {slot.batchNo}</button>
          </div>}
        </li>;
      })}
    </ul>}
  </section>;
}
