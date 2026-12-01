import { useCallback, useEffect, useRef, useState } from "react";
import { newCorrelation, runQuery, sendCommand, subscribeChanges, type Rejection } from "../ipc";
import type { AmendmentView, InvoiceLineView, MedView, ProvisionalLot, ProvisionalView, ReceiptView, ResolveResult } from "../types";
import "./Receiving.css";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);
const rupees = (paise: number) => (paise / 100).toFixed(2);
const paise = (text: string) => Math.round(Number(text) * 100);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return r.message || r.code;
  }
  return String(e);
}

const isStale = (e: unknown) => Boolean(e && typeof e === "object" && "code" in e && (e as Rejection).code === "STALE_VERSION");

// Unconfirmed edits are kept per receipt, so closing the screen or a crash loses nothing.
// A saved edit comes back only while nobody has checked that line since (the line version).
const draftKey = (receiptId: string) => `rx.receive.drafts.v1:${receiptId}`;

const PROBLEMS: Record<string, string> = {
  short: "Short - fewer than billed", wrong_batch: "Wrong batch", expired: "Expired or near expiry",
  unordered: "Not ordered", breakage: "Broken / damaged", missing_scheme: "Free goods missing",
};

const OUTCOMES: { key: "accept" | "amend" | "return" | "hold"; label: string; hint: string }[] = [
  { key: "accept", label: "Accept as it is", hint: "Keep the goods as they came" },
  { key: "amend", label: "Correct the bill", hint: "The bill was wrong; fix it" },
  { key: "return", label: "Return", hint: "Send these back to the distributor" },
  { key: "hold", label: "Hold", hint: "Noted only - nothing in stock changes" },
];

const CONCERN_TEXT: Record<string, string> = {
  not_received: "sold from stock, but nothing of this arrived - needs a count",
  returned: "some of this is being returned",
  hold: "on hold with the distributor",
};

const FORMS = ["tablet", "capsule", "syrup", "cream", "ointment", "drops", "injection", "sachet"];

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function fmtShortDate(iso?: string | null): string {
  if (!iso) return "\u2014";
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  return `${Number(m[3])} ${MONTHS[Number(m[2]) - 1] ?? m[2]} ${m[1]}`;
}
function fmtExp(iso?: string | null): string {
  if (!iso) return "\u2014";
  const m = /^(\d{4})-(\d{2})/.exec(iso);
  if (!m) return iso;
  return `${MONTHS[Number(m[2]) - 1] ?? m[2]} ${m[1]}`;
}

type IssueTab = "arrival" | "damaged" | "unordered" | "fixbill";

function guessMedicineMeta(rawName: string): { form: string; strength: string } {
  const upper = rawName.toUpperCase();
  let form = "tablet";
  if (/\bCREAM\b/.test(upper)) form = "cream";
  else if (/\bOINT(?:MENT)?\b|\bGEL\b/.test(upper)) form = "ointment";
  else if (/\bCAP(?:SULE|ULES|S)?\b/.test(upper)) form = "capsule";
  else if (/\bSYR(?:UP)?\b|\bSUSP(?:ENSION)?\b|\bLIQ\b/.test(upper)) form = "syrup";
  else if (/\bDROP(?:S)?\b/.test(upper)) form = "drops";
  else if (/\bINJ(?:ECTION)?\b/.test(upper)) form = "injection";
  else if (/\bSACHET\b/.test(upper)) form = "sachet";
  const strMatch = /\b(\d+(?:\.\d+)?\s*(?:MG|MCG|G|ML|IU|%))\b/i.exec(rawName);
  const strength = strMatch ? strMatch[1].replace(/\s+/g, "").toLowerCase() : "";
  return { form, strength };
}

type BatchDraft = { batchNo: string; exp: string; mrp: string; qty: string };
type Candidate = { productId: string; brand: string; molecule: string; strength: string; form: string; score: number };
type Fix = { orderedQty: string; freeQty: string; batchNo: string; exp: string; mrp: string; rate: string; reason: string };

const expected = (line: InvoiceLineView) => line.orderedQty + (line.freeQty ?? 0);

// What the bill said is where the count starts; the pharmacist changes only what the goods contradict.
function cleanBatches(rows: BatchDraft[]): BatchDraft[] {
  const real = rows.filter((b) => b.batchNo.trim() !== "" || (Number(b.qty) || 0) > 0);
  return real.length > 0 ? real : rows.slice(0, 1);
}

function seed(line: InvoiceLineView): BatchDraft[] {
  const found = line.batches?.length
    ? line.batches
    : [{ batchNo: line.batchNo, exp: line.exp, mrp: line.mrp, receivedQty: line.verified ? line.receivedQty : expected(line) }];
  return cleanBatches(found.map((b) => ({ batchNo: b.batchNo, exp: b.exp, mrp: rupees(b.mrp), qty: String(b.receivedQty) })));
}

const fixFor = (line: InvoiceLineView): Fix => ({
  orderedQty: String(line.orderedQty), freeQty: String(line.freeQty ?? 0), batchNo: line.batchNo, exp: line.exp,
  mrp: rupees(line.mrp), rate: rupees(line.rate), reason: "",
});

/**
 * Checking the goods against the bill.
 *
 * The bill is a claim; the cartons are the fact. Nothing joins stock until the
 * pharmacist has said, line by line, what arrived. Every correction keeps what the
 * bill said, every problem gets a decision, and goods already sold before this check
 * are shown so nothing sold is ever lost track of.
 */
export function BillCheck({ receiptId, onClose, onAccepted }: {
  receiptId: string;
  onClose: () => void;
  onAccepted: (batches: number) => void;
}) {
  const [receipt, setReceipt] = useState<ReceiptView | null>(null);
  const [amendments, setAmendments] = useState<AmendmentView[]>([]);
  const [lots, setLots] = useState<ProvisionalLot[]>([]);
  const [drafts, setDrafts] = useState<Record<string, BatchDraft[]>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [binding, setBinding] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [lineSuggestions, setLineSuggestions] = useState<Record<string, Candidate[]>>({});
  const [medSearch, setMedSearch] = useState("");
  const [searchHits, setSearchHits] = useState<MedView[]>([]);
  const [newMed, setNewMed] = useState({ brand: "", molecule: "", strength: "", form: "tablet", pack: "", hsn: "", gstPct: "", mfr: "" });
  const [expandedLine, setExpandedLine] = useState<string | null>(null);
  const [issueTab, setIssueTab] = useState<IssueTab>("arrival");
  const [fixing, setFixing] = useState<string | null>(null);
  const [fix, setFix] = useState<Fix | null>(null);
  const [reporting, setReporting] = useState<string | null>(null);
  const [problem, setProblem] = useState({ kind: "short", qty: "1", note: "" });
  const [issueOutcome, setIssueOutcome] = useState<"return" | "hold" | "accept">("return");
  const [issueCredit, setIssueCredit] = useState("");
  const [credit, setCredit] = useState<Record<string, string>>({});
  const drawer = useRef<HTMLElement>(null);
  const lineRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const draftsRef = useRef<Record<string, BatchDraft[]>>({});
  const seeds = useRef<Record<string, string>>({});
  const restored = useRef(false);
  draftsRef.current = drafts;

  const inv = receipt?.invoice ?? null;
  const lines = inv?.lines ?? [];
  const dirtyLines = new Set(lines.filter((l) => drafts[l.lineId]
    && JSON.stringify(cleanBatches(drafts[l.lineId])) !== JSON.stringify(seed(l))).map((l) => l.lineId));
  const hasUnconfirmed = dirtyLines.size > 0;
  const requestClose = useCallback(() => {
    if (busy) return;
    if (hasUnconfirmed && !window.confirm("Close this bill? Your unconfirmed changes stay on this PC and come back when you open it again.")) return;
    onClose();
  }, [busy, hasUnconfirmed, onClose]);

  const load = useCallback(async (confirmedLineId?: string) => {
    let data: ReceiptView | null;
    try {
      data = (await runQuery<ReceiptView | null>({ name: "receiving.getReceipt", params: { id: receiptId } })).data;
    } catch (e) {
      setMsg(describe(e));
      return;
    }
    if (!data) { setMsg("This receipt could not be found."); return; }
    setReceipt(data);
    let saved: Record<string, { version: number; rows: BatchDraft[] }> = {};
    if (!restored.current) {
      restored.current = true;
      try { saved = JSON.parse(localStorage.getItem(draftKey(receiptId)) || "{}"); } catch { saved = {}; }
    }
    const next = { ...draftsRef.current };
    for (const l of data.invoice?.lines ?? []) {
      const fresh = seed(l);
      const draft = next[l.lineId];
      const untouched = !draft || JSON.stringify(draft) === seeds.current[l.lineId];
      if (l.lineId === confirmedLineId || untouched) {
        const keep = saved[l.lineId];
        next[l.lineId] = l.lineId !== confirmedLineId && keep && keep.version === (l.version ?? 0) ? cleanBatches(keep.rows) : fresh;
      }
      seeds.current[l.lineId] = JSON.stringify(fresh);
    }
    draftsRef.current = next;
    setDrafts(next);
    const unboundLines = (data.invoice?.lines ?? []).filter((l) => !l.medId && l.medName);
    if (unboundLines.length > 0) {
      Promise.all(
        unboundLines.map(async (l) => {
          try {
            const res = await runQuery<{ candidates: Candidate[] }>({
              name: "inventory.resolveProduct",
              params: { name: l.medName, threshold: 0.95 },
            });
            return [l.lineId, res.data?.candidates ?? []] as const;
          } catch {
            return [l.lineId, [] as Candidate[]] as const;
          }
        })
      ).then((pairs) => {
        setLineSuggestions(Object.fromEntries(pairs));
      }).catch(() => {});
    } else {
      setLineSuggestions({});
    }
    const invoiceId = data.invoice?.invoiceId ?? data.invoiceId;
    runQuery<AmendmentView[]>({ name: "receiving.getAmendments", params: { invoiceId } })
      .then((a) => setAmendments(Array.isArray(a.data) ? a.data : []))
      .catch(() => { /* the list is a record; checking works without it */ });
    runQuery<ProvisionalView>({ name: "ledger.getProvisional", params: {} })
      .then((p) => setLots((p.data?.lots ?? []).filter((l) => l.invoiceId === invoiceId)))
      .catch(() => { /* sold-before-check is shown when it can be read */ });
  }, [receiptId]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    let timer: number | undefined;
    const stop = subscribeChanges([`receipt:${receiptId}`], () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => { void load(); }, 150);
    }, () => { void load(); });
    return () => { window.clearTimeout(timer); stop(); };
  }, [receiptId, load]);

  useEffect(() => {
    if (!receipt) return;
    const keep: Record<string, { version: number; rows: BatchDraft[] }> = {};
    for (const l of lines) if (dirtyLines.has(l.lineId)) keep[l.lineId] = { version: l.version ?? 0, rows: drafts[l.lineId] };
    try {
      if (Object.keys(keep).length) localStorage.setItem(draftKey(receiptId), JSON.stringify(keep));
      else localStorage.removeItem(draftKey(receiptId));
    } catch { /* storage full or blocked: the unload guard still warns */ }
  }, [drafts, receipt]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") requestClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [requestClose]);

  useEffect(() => {
    if (!hasUnconfirmed && !busy) return;
    const preventLoss = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", preventLoss);
    return () => window.removeEventListener("beforeunload", preventLoss);
  }, [hasUnconfirmed, busy]);

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    drawer.current?.querySelector<HTMLButtonElement>("button")?.focus();
    return () => previous?.focus();
  }, []);

  // One place for "run a command, then refresh": every action reports its own failure.
  async function act(work: () => Promise<string | void>) {
    if (busy) return;
    setBusy(true);
    setMsg("");
    try {
      const done = await work();
      if (done) setMsg(done);
    } catch (e) {
      if (isStale(e)) await load();
      setMsg(describe(e));
    } finally {
      setBusy(false);
    }
  }

  function edit(lineId: string, i: number, patch: Partial<BatchDraft>) {
    setDrafts((d) => {
      const rows = [...(d[lineId] ?? [])];
      rows[i] = { ...rows[i], ...patch };
      return { ...d, [lineId]: rows };
    });
  }

  function addBatch(lineId: string) {
    setDrafts((d) => {
      const rows = d[lineId] ?? [];
      const last = rows[rows.length - 1];
      return { ...d, [lineId]: [...rows, { batchNo: "", exp: last?.exp ?? "", mrp: last?.mrp ?? "", qty: "0" }] };
    });
  }

  function removeBatch(lineId: string, i: number) {
    setDrafts((d) => ({ ...d, [lineId]: (d[lineId] ?? []).filter((_, j) => j !== i) }));
  }

  async function openBinder(line: InvoiceLineView) {
    if (binding === line.lineId) { setBinding(null); return; }
    const guessed = guessMedicineMeta(line.medName);
    setBinding(line.lineId);
    setCandidates(lineSuggestions[line.lineId] ?? []);
    setMedSearch("");
    setSearchHits([]);
    setNewMed({
      brand: line.medName,
      molecule: "",
      strength: guessed.strength,
      form: guessed.form,
      pack: guessed.form === "tablet" || guessed.form === "capsule" ? "10s" : "",
      hsn: line.hsn ?? "",
      gstPct: line.gstRateBps ? String(line.gstRateBps / 100) : "",
      mfr: line.mfr ?? "",
    });
    lineRefs.current[line.lineId]?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
    try {
      const r = await runQuery<{ candidates: Candidate[] }>({
        name: "inventory.resolveProduct", params: { name: line.medName, threshold: 0.95 },
      });
      setCandidates(r.data.candidates ?? []);
    } catch (e) {
      setMsg(describe(e));
    }
  }

  async function searchCatalogue(q: string) {
    setMedSearch(q);
    if (!q.trim()) { setSearchHits([]); return; }
    try {
      const res = await runQuery<ResolveResult>({ name: "search.resolve", params: { q: q.trim() } });
      setSearchHits(res.data?.exact?.slice(0, 6) ?? []);
    } catch { setSearchHits([]); }
  }

  const bind = (lineId: string, medId: string) => act(async () => {
    await sendCommand({
      name: "receiving.bindLine", payload: { invoiceId: inv?.invoiceId, lineId, medId }, correlation: newCorrelation(),
    });
    setBinding(null);
    await load();
    const nextUnbound = lines.find((l) => l.lineId !== lineId && !l.medId);
    if (nextUnbound) void openBinder(nextUnbound);
  });

  const catalogueAndBind = (lineId: string) => {
    if (!newMed.brand.trim()) {
      setMsg("Enter the medicine name.");
      return Promise.resolve();
    }
    const gstBps = newMed.gstPct.trim() ? Math.max(0, Math.round(Number(newMed.gstPct) * 100)) : 0;
    return act(async () => {
      const r = await sendCommand({
        name: "inventory.catalogueProduct",
        payload: {
          brand: newMed.brand.trim(),
          molecule: newMed.molecule.trim(),
          strength: newMed.strength.trim(),
          form: newMed.form,
          pack: newMed.pack.trim(),
          hsn: newMed.hsn.trim(),
          gstRateBps: Number.isFinite(gstBps) ? gstBps : 0,
          mfr: newMed.mfr.trim(),
        },
        correlation: newCorrelation(),
      });
      await sendCommand({
        name: "receiving.bindLine",
        payload: { invoiceId: inv?.invoiceId, lineId, medId: r.result.productId as string }, correlation: newCorrelation(),
      });
      setBinding(null);
      await load();
      const nextUnbound = lines.find((l) => l.lineId !== lineId && !l.medId);
      if (nextUnbound) void openBinder(nextUnbound);
    });
  };

  const confirmLine = (line: InvoiceLineView) => act(async () => {
    const rows = drafts[line.lineId] ?? [];
    await sendCommand({
      name: "receiving.verifyLine",
      payload: {
        receiptId, lineId: line.lineId,
        batches: rows.map((b) => ({ batchNo: b.batchNo.trim(), exp: b.exp, mrp: paise(b.mrp), receivedQty: Number(b.qty) })),
        ...(typeof line.version === "number" ? { baseVersion: line.version } : {}),
      },
      correlation: newCorrelation(),
    });
    await load(line.lineId);
    return `Checked ${line.medName}.`;
  });

  const checkAllAsBilled = () => act(async () => {
    const r = await sendCommand({ name: "receiving.verifyAllAsBilled", payload: { receiptId }, correlation: newCorrelation() });
    const done = ((r.result.verified as string[] | undefined) ?? []).length;
    const skipped = (r.result.skipped as { medName: string; reason: string }[] | undefined) ?? [];
    await load();
    return `${done} line${done === 1 ? "" : "s"} checked as billed.`
      + (skipped.length ? ` ${skipped.length} need a look: ${skipped.map((s) => `${s.medName || "a line"} (${s.reason})`).join("; ")}.` : "");
  });

  const accept = () => act(async () => {
    const r = await sendCommand({
      name: "receiving.acceptGoods",
      payload: { receiptId, ...(typeof receipt?.version === "number" ? { expectedVersion: receipt.version } : {}) },
      correlation: newCorrelation(),
    });
    try { localStorage.removeItem(draftKey(receiptId)); } catch { /* nothing kept */ }
    onAccepted(((r.result.batches as unknown[]) ?? []).length);
  });

  const saveFix = (line: InvoiceLineView) => {
    if (!fix || !inv) return Promise.resolve();
    if (!fix.reason.trim()) { setMsg("Say why the bill is being corrected."); return Promise.resolve(); }
    return act(async () => {
      const was = fixFor(line);
      const payload: Record<string, unknown> = { invoiceId: inv.invoiceId, lineId: line.lineId, reason: fix.reason.trim() };
      if (fix.orderedQty !== was.orderedQty) payload.orderedQty = Number(fix.orderedQty);
      if (fix.freeQty !== was.freeQty) payload.freeQty = Number(fix.freeQty);
      if (fix.batchNo !== was.batchNo) payload.batchNo = fix.batchNo.trim();
      if (fix.exp !== was.exp) payload.exp = fix.exp;
      if (fix.mrp !== was.mrp) payload.mrp = paise(fix.mrp);
      if (fix.rate !== was.rate) payload.rate = paise(fix.rate);
      if (Object.keys(payload).length === 3) { setMsg("Nothing was changed."); return; }
      await sendCommand({ name: "receiving.amendLine", payload, correlation: newCorrelation() });
      setFixing(null);
      await load(line.lineId);
      return `Corrected ${line.medName}; the bill's own figures are kept in the list below.`;
    });
  };

  const decide = (discrepancyId: string, outcome: "accept" | "amend" | "return" | "hold") => act(async () => {
    await sendCommand({ name: "receiving.decideDiscrepancy", payload: { discrepancyId, outcome }, correlation: newCorrelation() });
    await load();
  });

  const expectCredit = (discrepancyId: string) => act(async () => {
    const amount = paise(credit[discrepancyId] || "0");
    await sendCommand({ name: "receiving.expectCreditNote", payload: { discrepancyId, amount }, correlation: newCorrelation() });
    await load();
    return `Credit note of ${money(amount)} expected from the distributor.`;
  });

  const markNote = (a: AmendmentView) => act(async () => {
    await sendCommand({
      name: "receiving.markAmendmentNote",
      payload: { invoiceId: inv?.invoiceId, amendmentId: a.amendmentId, raised: !a.noteRaised },
      correlation: newCorrelation(),
    });
    await load();
  });

  const saveQuickIssue = (line: InvoiceLineView, kind: "breakage" | "unordered") => act(async () => {
    const qtyNum = Math.max(0, Number(problem.qty) || 0);
    const raised = await sendCommand({
      name: "receiving.raiseDiscrepancy",
      payload: { receiptId, lineId: line.lineId, kind, qty: qtyNum, note: problem.note.trim() },
      correlation: newCorrelation(),
    });
    const discId = String(raised.result.discrepancyId || "");
    if (discId) {
      await sendCommand({
        name: "receiving.decideDiscrepancy",
        payload: { discrepancyId: discId, outcome: issueOutcome },
        correlation: newCorrelation(),
      });
      if (issueOutcome === "return" && Number(issueCredit) > 0) {
        await sendCommand({
          name: "receiving.expectCreditNote",
          payload: { discrepancyId: discId, amount: paise(issueCredit) },
          correlation: newCorrelation(),
        });
      }
    }
    setExpandedLine(null);
    setProblem({ kind: "short", qty: "1", note: "" });
    setIssueCredit("");
    await load();
    return `Recorded ${kind === "breakage" ? "damage" : "unordered item"} for ${line.medName}.`;
  });

  const saveArrivalAndCheck = (line: InvoiceLineView) => act(async () => {
    const rows = drafts[line.lineId] ?? [];
    const total = rows.reduce((s, b) => s + (Number(b.qty) || 0), 0);
    const short = expected(line) - total;
    await sendCommand({
      name: "receiving.verifyLine",
      payload: {
        receiptId, lineId: line.lineId,
        batches: rows.map((b) => ({ batchNo: b.batchNo.trim(), exp: b.exp, mrp: paise(b.mrp), receivedQty: Number(b.qty) })),
        ...(typeof line.version === "number" ? { baseVersion: line.version } : {}),
      },
      correlation: newCorrelation(),
    });
    if (short > 0 && !(receipt?.discrepancies ?? []).some((d) => d.lineId === line.lineId && d.kind === "short")) {
      const raised = await sendCommand({
        name: "receiving.raiseDiscrepancy",
        payload: { receiptId, lineId: line.lineId, kind: "short", qty: short, note: "arrived short of bill" },
        correlation: newCorrelation(),
      });
      const discId = String(raised.result.discrepancyId || "");
      if (discId) {
        await sendCommand({ name: "receiving.decideDiscrepancy", payload: { discrepancyId: discId, outcome: "return" }, correlation: newCorrelation() });
      }
    }
    setExpandedLine(null);
    await load(line.lineId);
    return `Checked ${line.medName}.`;
  });

  const unbound = lines.filter((l) => !l.medId);
  const unchecked = lines.filter((l) => !l.verified || dirtyLines.has(l.lineId));
  const open = ["opened", "verifying"].includes(receipt?.status || "");
  const undecided = (receipt?.discrepancies ?? []).filter((d) => !d.outcome);
  const canAccept = lines.length > 0 && unbound.length === 0 && unchecked.length === 0 && !hasUnconfirmed && open;
  const soldBefore = lots.reduce((s, l) => s + l.soldUnits, 0);
  const lineName = (lineId: string | null) => lines.find((l) => l.lineId === lineId)?.medName ?? "this bill";

  function toggleLineEditor(line: InvoiceLineView) {
    if (expandedLine === line.lineId) {
      setExpandedLine(null);
      setFixing(null);
      setReporting(null);
      return;
    }
    setExpandedLine(line.lineId);
    setIssueTab("arrival");
    setFixing(null);
    setReporting(null);
    setProblem({ kind: "short", qty: "1", note: "" });
    setIssueOutcome("return");
    setIssueCredit("");
  }

  return (
    <div className="rcvck-overlay" onClick={(e) => { if (e.target === e.currentTarget) requestClose(); }}>
      <aside className="rcvck-modal rcvck" role="dialog" aria-modal="true" aria-label="Check the goods against the bill" ref={drawer}
        onKeyDown={(event) => {
          if (event.key !== "Tab") return;
          const controls = drawer.current?.querySelectorAll<HTMLElement>("button:not(:disabled), input:not(:disabled), select:not(:disabled)");
          if (!controls?.length) return;
          const first = controls[0], last = controls[controls.length - 1];
          if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
          else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
        }}>
        <div className="drawer__head">
          <div>
            <h3 className="rcvck__title">Bill {inv?.invoiceNo || ""}</h3>
            <div className="rcvck__sub">{inv?.distributor} &middot; {fmtShortDate(inv?.date)} &middot; {lines.length} item{lines.length === 1 ? "" : "s"}</div>
          </div>
          <div className="rcvck__headacts">
            <button className="btn btn--sm btn--ghost" disabled={busy} onClick={requestClose}>Close</button>
          </div>
        </div>

        <div className="rcvck__body">
          {unbound.length > 0 && (
            <div className="rcvck__blocker" role="status">
              <span>
                <b>{unbound.length} new medicine{unbound.length === 1 ? "" : "s"}</b> not in your shop list yet &mdash; link {unbound.length === 1 ? "it" : "them"} to add to stock.
              </span>
              <button type="button" className="btn btn--sm btn--primary" onClick={() => void openBinder(unbound[0])}>
                Add / Match {unbound[0].medName} &rarr;
              </button>
            </div>
          )}

          {lots.length > 0 && (
            <div className="rcvck__prov" role="status">
              <b>Already on your shelf from this bill.</b> These goods were put on sale before checking
              {soldBefore > 0 ? ` — ${soldBefore} unit${soldBefore === 1 ? " has" : "s have"} been sold already` : ""}.
              Confirming each line updates the real batch.
            </div>
          )}

          {lines.length === 0 && <div className="rcvck__empty">Loading&hellip;</div>}

          {lines.length > 0 && (
            <div className="rcvck__colhead rcvck__colhead--clean" aria-hidden="true">
              <span>#</span>
              <span>Medicine</span>
              <span>Batch &amp; Expiry</span>
              <span className="mail__r">MRP</span>
              <span className="mail__c">Qty</span>
              <span className="mail__r">Status</span>
            </div>
          )}

          {lines.map((l, idx) => {
            const rows = drafts[l.lineId] ?? [];
            const total = rows.reduce((s, b) => s + (Number(b.qty) || 0), 0);
            const short = expected(l) - total;
            const lineLots = lots.filter((p) => p.lineId === l.lineId);
            const problems = (receipt?.discrepancies ?? []).filter((d) => d.lineId === l.lineId);
            const isDirty = dirtyLines.has(l.lineId);
            const isExpanded = expandedLine === l.lineId || fixing === l.lineId || reporting === l.lineId;
            const needsMatch = !l.medId;
            const batchChanged = rows.length > 1 || (rows[0]?.batchNo && rows[0].batchNo !== l.batchNo) || (rows[0]?.exp && rows[0].exp !== l.exp);
            return (
              <div
                key={l.lineId}
                ref={(el) => { lineRefs.current[l.lineId] = el; }}
                className={"rcvck__rowcard" + (needsMatch ? " rcvck__rowcard--unbound" : l.verified && !isDirty ? " rcvck__rowcard--done" : "")}
              >
                <div className="rcvck__row rcvck__row--clean">
                  <div className="rcvck__num">{idx + 1}</div>
                  <div className="rcvck__medcol">
                    <div className="rcvck__medname">
                      <b>{l.medName}</b>
                      {l.medId ? (
                        l.matchedBrand && l.matchedBrand !== l.medName && <span className="rcvck__bound">&rarr; {l.matchedBrand}</span>
                      ) : (
                        <button type="button" className="rcvck__matchbtn" onClick={() => void openBinder(l)}>
                          Add / Match
                        </button>
                      )}
                    </div>
                    {!l.medId && (lineSuggestions[l.lineId]?.length ?? 0) > 0 && binding !== l.lineId && (
                      <div className="rcvck__suggest">
                        <span>Same as <b>{lineSuggestions[l.lineId][0].brand}</b>?</span>
                        <button
                          type="button"
                          className="btn btn--sm btn--primary"
                          disabled={busy}
                          onClick={() => void bind(l.lineId, lineSuggestions[l.lineId][0].productId)}
                        >
                          Yes, same medicine
                        </button>
                        <button type="button" className="btn btn--sm btn--ghost" onClick={() => void openBinder(l)}>
                          Other / New
                        </button>
                      </div>
                    )}
                    {lineLots.map((p) => (
                      <div key={p.batchId} className="rcvck__chip" role="note">
                        {p.soldUnits > 0 ? `${p.soldUnits} sold before this check` : "on sale before this check"}
                        {p.concern && <> &mdash; {CONCERN_TEXT[p.concern] ?? p.concern}</>}
                      </div>
                    ))}
                  </div>

                  <div className="rcvck__batchexpread">
                    {(() => {
                      const visibleRows = cleanBatches(rows);
                      if (visibleRows.length > 1) {
                        return <span>{visibleRows.map((b) => `${b.batchNo || "\u2014"} (${b.qty})`).join(", ")}</span>;
                      }
                      const b0 = visibleRows[0];
                      return (
                        <>
                          <span className={"mono" + (batchChanged ? " rcvck__changedtxt" : "")}>{b0?.batchNo || "\u2014"}</span>
                          <span className="muted"> &middot; {fmtExp(b0?.exp)}</span>
                        </>
                      );
                    })()}
                  </div>

                  <div className="mail__r rcvck__mrpread">
                    {money(paise(rows[0]?.mrp) || l.mrp)}
                  </div>

                  <div className="mail__c rcvck__qtyread">
                    <b>{total}</b>
                    {(l.freeQty ?? 0) > 0 && short === 0 && <small className="muted"> ({l.orderedQty}+{l.freeQty} free)</small>}
                    {short !== 0 && (
                      <small className={short > 0 ? "rcvck__short" : "rcvck__over"}>
                        {" "}({short > 0 ? `${short} short` : `+${-short} extra`})
                      </small>
                    )}
                  </div>

                  <div className="rcvck__actcol">
                    {!isExpanded && (
                      isDirty ? (
                        <button className="btn btn--sm btn--primary" disabled={busy} onClick={() => confirmLine(l)}>
                          {l.verified ? "Re-check" : "Save"}
                        </button>
                      ) : l.verified ? (
                        <span className="rcvck__ok">&#10003; OK</span>
                      ) : (
                        <button className="btn btn--sm btn--primary" disabled={busy} onClick={() => confirmLine(l)}>
                          Confirm
                        </button>
                      )
                    )}
                    <button
                      type="button"
                      className={"btn btn--sm " + (isExpanded ? "btn--primary" : "btn--ghost")}
                      aria-label={`Change or report issue for ${l.medName}`}
                      aria-expanded={isExpanded}
                      onClick={() => toggleLineEditor(l)}
                    >
                      {isExpanded ? "Done" : "Change"}
                    </button>
                  </div>
                </div>

                {isExpanded && (
                  <div className="rcvck__drawer">
                    <div className="rcvck__issuetabs" role="tablist" aria-label={`Correction options for ${l.medName}`}>
                      <button type="button" role="tab" aria-selected={issueTab === "arrival"}
                        className={"seg-tab" + (issueTab === "arrival" ? " is-active" : "")}
                        onClick={() => { setIssueTab("arrival"); setFixing(null); setReporting(null); }}>
                        Wrong batch / expiry / qty
                      </button>
                      <button type="button" role="tab" aria-selected={issueTab === "damaged"}
                        className={"seg-tab" + (issueTab === "damaged" ? " is-active" : "")}
                        onClick={() => { setIssueTab("damaged"); setFixing(null); setProblem({ kind: "breakage", qty: "1", note: "" }); }}>
                        Damaged / expired
                      </button>
                      <button type="button" role="tab" aria-selected={issueTab === "unordered"}
                        className={"seg-tab" + (issueTab === "unordered" ? " is-active" : "")}
                        onClick={() => { setIssueTab("unordered"); setFixing(null); setProblem({ kind: "unordered", qty: String(expected(l)), note: "" }); }}>
                        Didn&rsquo;t order this
                      </button>
                      <button type="button" role="tab" aria-selected={issueTab === "fixbill"}
                        className={"seg-tab" + (issueTab === "fixbill" ? " is-active" : "")}
                        aria-label={`Correct the bill for ${l.medName}`}
                        onClick={() => { setIssueTab("fixbill"); setFixing(l.lineId); setFix(fixFor(l)); }}>
                        Fix bill print
                      </button>
                    </div>

                    {issueTab === "arrival" && (
                      <div className="rcvck__fix">
                        <div className="rcvck__batchscroll">
                          <table className="rcvck__batches">
                            <thead>
                              <tr>
                                <th>Batch on strip</th>
                                <th>Expiry</th>
                                <th className="mail__r">MRP (₹)</th>
                                <th className="mail__c">Arrived qty</th>
                                <th aria-label="Remove" />
                              </tr>
                            </thead>
                            <tbody>
                              {rows.map((b, i) => (
                                <tr key={i}>
                                  <td>
                                    <input aria-label={`${l.medName} batch ${i + 1}`} disabled={busy} value={b.batchNo}
                                      onChange={(e) => edit(l.lineId, i, { batchNo: e.target.value })}
                                      className={b.batchNo && b.batchNo !== l.batchNo ? "rcvck__diff" : ""} />
                                  </td>
                                  <td>
                                    <input aria-label={`${l.medName} expiry ${i + 1}`} disabled={busy} type="date" value={b.exp}
                                      onChange={(e) => edit(l.lineId, i, { exp: e.target.value })} />
                                  </td>
                                  <td>
                                    <input aria-label={`${l.medName} MRP ${i + 1}`} disabled={busy} type="number" step="0.01" min={0} value={b.mrp}
                                      onChange={(e) => edit(l.lineId, i, { mrp: e.target.value })} />
                                  </td>
                                  <td className="mail__c">
                                    <input aria-label={`${l.medName} quantity ${i + 1}`} disabled={busy} type="number" min={0} className="rcvck__qty"
                                      value={b.qty} onChange={(e) => edit(l.lineId, i, { qty: e.target.value })} />
                                  </td>
                                  <td>
                                    {rows.length > 1 && (
                                      <button className="rcvck__x" disabled={busy} title="Remove this batch"
                                        onClick={() => removeBatch(l.lineId, i)}>&times;</button>
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        <div className="rcvck__binderfoot" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
                          <button type="button" className="btn btn--sm btn--ghost" disabled={busy} onClick={() => addBatch(l.lineId)}>
                            + Split across 2 batches
                          </button>
                          <div style={{ display: "flex", gap: "0.45rem" }}>
                            <button type="button" className="btn btn--sm btn--ghost" onClick={() => setExpandedLine(null)}>Cancel</button>
                            <button type="button" className="btn btn--sm btn--primary" disabled={busy} onClick={() => void saveArrivalAndCheck(l)}>
                              {short > 0 ? `Save (${short} short)` : l.verified ? "Re-check" : "Save"}
                            </button>
                          </div>
                        </div>
                      </div>
                    )}

                    {(issueTab === "damaged" || issueTab === "unordered") && (
                      <div className="rcvck__fix">
                        <div className="rcvck__newmedrow">
                          <label>{issueTab === "damaged" ? "How many damaged?" : "Qty not ordered"}
                            <input aria-label="Units affected" type="number" min={1} value={problem.qty}
                              onChange={(e) => setProblem({ ...problem, qty: e.target.value })} />
                          </label>
                          <label>What to do?
                            <select value={issueOutcome} onChange={(e) => setIssueOutcome(e.target.value as "return" | "hold" | "accept")}>
                              <option value="return">Return to distributor (for credit)</option>
                              <option value="hold">Hold aside</option>
                              <option value="accept">Keep anyway</option>
                            </select>
                          </label>
                          {issueOutcome === "return" && (
                            <label>Credit expected (₹, optional)
                              <input type="number" min={0} step="0.01" placeholder="0.00" value={issueCredit}
                                onChange={(e) => setIssueCredit(e.target.value)} />
                            </label>
                          )}
                          <label>Note (optional)
                            <input aria-label="Problem note" value={problem.note} placeholder="e.g. crushed strips"
                              onChange={(e) => setProblem({ ...problem, note: e.target.value })} />
                          </label>
                        </div>
                        <div className="rcvck__binderfoot">
                          <button type="button" className="btn btn--sm btn--primary" disabled={busy}
                            onClick={() => void saveQuickIssue(l, issueTab === "damaged" ? "breakage" : "unordered")}>
                            Save
                          </button>
                          <button type="button" className="btn btn--sm btn--ghost" onClick={() => setExpandedLine(null)}>Cancel</button>
                        </div>
                      </div>
                    )}

                    {issueTab === "fixbill" && fix && (
                      <div className="rcvck__fix">
                        <div className="rcvck__binderhd">Correct what the bill printed (original bill values stay in the audit trail):</div>
                        <div className="rcvck__newmedrow">
                          <label>Billed qty<input type="number" min={0} value={fix.orderedQty} onChange={(e) => setFix({ ...fix, orderedQty: e.target.value })} /></label>
                          <label>Free qty<input type="number" min={0} value={fix.freeQty} onChange={(e) => setFix({ ...fix, freeQty: e.target.value })} /></label>
                          <label>Batch<input value={fix.batchNo} onChange={(e) => setFix({ ...fix, batchNo: e.target.value })} /></label>
                          <label>Expiry<input type="date" value={fix.exp} onChange={(e) => setFix({ ...fix, exp: e.target.value })} /></label>
                          <label>MRP<input type="number" step="0.01" min={0} value={fix.mrp} onChange={(e) => setFix({ ...fix, mrp: e.target.value })} /></label>
                          <label>Rate<input type="number" step="0.01" min={0} value={fix.rate} onChange={(e) => setFix({ ...fix, rate: e.target.value })} /></label>
                        </div>
                        <label className="rcvck__why">Why is the bill wrong?
                          <input aria-label="Reason for the correction" value={fix.reason} maxLength={200}
                            onChange={(e) => setFix({ ...fix, reason: e.target.value })} />
                        </label>
                        <div className="rcvck__binderfoot">
                          <button className="btn btn--sm btn--primary" disabled={busy} onClick={() => saveFix(l)}>Save correction</button>
                          <button className="btn btn--sm btn--ghost" onClick={() => { setFixing(null); setExpandedLine(null); }}>Cancel</button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {problems.map((d) => (
                  <div key={d.discrepancyId} className="rcvck__problem">
                    <div>
                      <b>{PROBLEMS[d.kind] ?? d.kind}</b> &middot; {d.qty} unit{d.qty === 1 ? "" : "s"}{d.note && <> &middot; {d.note}</>}
                      {d.expectedCn > 0 && <> &middot; credit note expected {money(d.expectedCn)}</>}
                    </div>
                    <div className="rcvck__outcomes" role="group" aria-label={`What to do about ${PROBLEMS[d.kind] ?? d.kind} on ${l.medName}`}>
                      {OUTCOMES.map((o) => (
                        <button key={o.key} title={o.hint} disabled={busy}
                          className={"btn btn--sm" + (d.outcome === o.key ? " btn--primary" : " btn--ghost")}
                          aria-pressed={d.outcome === o.key} onClick={() => decide(d.discrepancyId, o.key)}>{o.label}</button>
                      ))}
                    </div>
                    {d.outcome === "hold" && <div className="rcvck__holdnote">Held: this is a note only. Stock is not changed.</div>}
                    {d.outcome === "return" && (
                      <div className="rcvck__credit">
                        <label>Credit note expected (&#8377;)
                          <input aria-label="Credit note amount" type="number" min={0} step="0.01" value={credit[d.discrepancyId] ?? ""}
                            onChange={(e) => setCredit({ ...credit, [d.discrepancyId]: e.target.value })} />
                        </label>
                        <button className="btn btn--sm" disabled={busy || !credit[d.discrepancyId]} onClick={() => expectCredit(d.discrepancyId)}>Expect it</button>
                      </div>
                    )}
                  </div>
                ))}

                {binding === l.lineId && (
                  <div className="rcvck__binder">
                    <div className="rcvck__binderhd">Link &ldquo;{l.medName}&rdquo; to your medicine list:</div>
                    <input
                      className="rcvck__medsearch"
                      placeholder="Search existing medicine by brand or salt…"
                      value={medSearch}
                      onChange={(e) => void searchCatalogue(e.target.value)}
                    />
                    {(searchHits.length > 0 || candidates.length > 0) && (
                      <div className="rcvck__cands">
                        {(searchHits.length > 0 ? searchHits : candidates).map((c) => (
                          <button key={c.productId} className="rcvck__cand" onClick={() => bind(l.lineId, c.productId)}>
                            <b>{c.brand}</b>
                            <small>{[c.molecule, c.strength, c.form].filter(Boolean).join(" \u00b7 ")}</small>
                          </button>
                        ))}
                      </div>
                    )}
                    <div className="rcvck__newmed">
                      <div className="rcvck__newmedhd">Or add as a new medicine to your shop master</div>
                      <div className="rcvck__newmedrow">
                        <label>Name<input value={newMed.brand} onChange={(e) => setNewMed({ ...newMed, brand: e.target.value })} /></label>
                        <label>Form
                          <select value={newMed.form} onChange={(e) => setNewMed({ ...newMed, form: e.target.value })}>
                            {FORMS.map((f) => <option key={f} value={f}>{f}</option>)}
                          </select>
                        </label>
                        <label>Packing<input value={newMed.pack} placeholder="10s / 10g" onChange={(e) => setNewMed({ ...newMed, pack: e.target.value })} /></label>
                        <label>Strength<input value={newMed.strength} placeholder="e.g. 10mg / 650mg" onChange={(e) => setNewMed({ ...newMed, strength: e.target.value })} /></label>
                        <label>Salt<input value={newMed.molecule} placeholder="e.g. sertaconazole" onChange={(e) => setNewMed({ ...newMed, molecule: e.target.value })} /></label>
                        <label>HSN Code<input value={newMed.hsn} placeholder="e.g. 3004" onChange={(e) => setNewMed({ ...newMed, hsn: e.target.value })} /></label>
                        <label>GST %<input type="number" min={0} max={28} step="0.5" value={newMed.gstPct} placeholder="e.g. 12" onChange={(e) => setNewMed({ ...newMed, gstPct: e.target.value })} /></label>
                        <label>Manufacturer<input value={newMed.mfr} placeholder="Company name" onChange={(e) => setNewMed({ ...newMed, mfr: e.target.value })} /></label>
                      </div>
                      <div className="rcvck__binderfoot">
                        <button className="btn btn--sm btn--primary" onClick={() => catalogueAndBind(l.lineId)}>Add &amp; link</button>
                        <button className="btn btn--sm btn--ghost" onClick={() => setBinding(null)}>Cancel</button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}

          {amendments.length > 0 && (
            <div className="rcvck__amends">
              <div className="rcvck__binderhd">Corrections made to this bill</div>
              {amendments.map((a) => (
                <label key={a.amendmentId} className="rcvck__amend">
                  <input type="checkbox" checked={a.noteRaised} disabled={busy} onChange={() => markNote(a)}
                    aria-label={`Debit/credit note raised for the correction to ${lineName(a.lineId)}`} />
                  <span>
                    <b>{lineName(a.lineId)}</b>: {Object.keys(a.actual).map((k) => `${k} ${String(a.original[k] ?? "-")} \u2192 ${String(a.actual[k])}`).join(", ")}
                    {" "}&middot; {a.reason}
                    {a.amountChange !== 0 && <> &middot; amount {a.amountChange > 0 ? "+" : ""}{money(a.amountChange)}</>}
                    {" "}&middot; {a.noteRaised ? "note raised with the distributor" : "tick when you have raised a note"}
                  </span>
                </label>
              ))}
            </div>
          )}
        </div>

        {msg && <div className="rcvck__msg">{msg}</div>}

        <div className="rcvck__foot">
          <span className="rcvck__progress">
            {!receipt ? "Loading receipt..." : lines.length === 0 ? "No lines in this receipt." : unbound.length > 0
              ? `Match ${unbound.length} medicine${unbound.length === 1 ? "" : "s"} above to enable Add to stock`
              : unchecked.length > 0
                ? `${unchecked.length} line${unchecked.length === 1 ? "" : "s"} left to check`
                : undecided.length > 0
                  ? `Every line checked. ${undecided.length} problem${undecided.length === 1 ? " has" : "s have"} no decision yet.`
                  : "Every line checked against the goods."}
          </span>
          <button className="btn" disabled={busy || unchecked.length === 0 || dirtyLines.size > 0 || !open}
            title="Everything matches the bill: batch, expiry, MRP and quantity (billed plus free)" onClick={checkAllAsBilled}>
            Check all as billed
          </button>
          <button
            className="btn btn--primary"
            disabled={busy || !canAccept}
            title={!canAccept && unbound.length > 0 ? `Match ${unbound.length} medicine(s) above first` : undefined}
            onClick={accept}
          >
            Add to stock
          </button>
        </div>
      </aside>
    </div>
  );
}
