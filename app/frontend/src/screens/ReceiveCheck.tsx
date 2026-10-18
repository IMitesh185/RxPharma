import { useCallback, useEffect, useRef, useState } from "react";
import { listDevices, newCorrelation, runQuery, sendCommand, subscribeChanges, type Rejection } from "../ipc";
import type { InvoiceLineView, PresenceView, ReceiptView, ScanView, StationResult } from "../types";
import { MatPanel } from "../components/MatPanel";
import { PhoneScannerBadge } from "../components/PhoneScannerBadge";
import { useStation } from "../hooks/useStation";

const money = (paise: number) => "\u20b9" + (paise / 100).toFixed(2);
const rupees = (paise: number) => (paise / 100).toFixed(2);

function describe(e: unknown): string {
  if (e && typeof e === "object" && "code" in e) {
    const r = e as Rejection;
    return r.message || r.code;
  }
  return String(e);
}

const isStale = (e: unknown) => Boolean(e && typeof e === "object" && "code" in e && (e as Rejection).code === "STALE_VERSION");

// Unconfirmed edits are kept here, per receipt, so closing the screen or a crash
// loses nothing (DP-6). A saved edit is restored only while nobody has checked
// that line since, which the line's version tells.
const draftKey = (receiptId: string) => `rx.receive.drafts.v1:${receiptId}`;

const FLAG_TEXT: Record<string, string> = {
  batch_differs: "batch differs from the bill", expiry_differs: "expiry differs from the bill",
  mrp_differs: "MRP differs from the bill", expired: "expired", line_unlinked: "bill line not linked to a medicine",
  batch_unread: "batch not read", expiry_unread: "expiry not read",
};

type BatchDraft = { batchNo: string; exp: string; mrp: string; qty: string };
type Candidate = { productId: string; brand: string; molecule: string; strength: string; form: string; score: number };

// What the bill said, as the starting point for what actually arrived. The
// pharmacist changes only what the goods contradict.
function seed(line: InvoiceLineView): BatchDraft[] {
  const found = line.batches?.length
    ? line.batches
    : [{ batchNo: line.batchNo, exp: line.exp, mrp: line.mrp, receivedQty: line.verified ? line.receivedQty : line.orderedQty }];
  return found.map((b) => ({
    batchNo: b.batchNo,
    exp: b.exp,
    mrp: rupees(b.mrp),
    qty: String(b.receivedQty),
  }));
}

const FORMS = ["tablet", "capsule", "syrup", "cream", "ointment", "drops", "injection", "sachet"];

/**
 * Checking goods against the bill.
 *
 * The bill is a claim; the cartons are the fact. Nothing here reaches stock until
 * the pharmacist has said, line by line, what actually arrived — including the
 * everyday case where one billed line turns up as two different batches.
 */
export function ReceiveCheck({ receiptId, onClose, onAccepted }: {
  receiptId: string;
  onClose: () => void;
  onAccepted: (batches: number) => void;
}) {
  const [receipt, setReceipt] = useState<ReceiptView | null>(null);
  const [drafts, setDrafts] = useState<Record<string, BatchDraft[]>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [binding, setBinding] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [newMed, setNewMed] = useState({ brand: "", molecule: "", strength: "", form: "tablet", pack: "" });
  const drawer = useRef<HTMLElement>(null);
  const [devices, setDevices] = useState<Record<string, string>>({});
  const [presence, setPresence] = useState<PresenceView[]>([]);
  const [conflicts, setConflicts] = useState<Set<string>>(new Set());
  const [placeFor, setPlaceFor] = useState<Record<string, string>>({});
  const draftsRef = useRef<Record<string, BatchDraft[]>>({});
  const seeds = useRef<Record<string, string>>({});
  const versions = useRef<Record<string, number>>({});
  const restored = useRef(false);
  draftsRef.current = drafts;
  const inv = receipt?.invoice ?? null;
  const lines = inv?.lines ?? [];
  const scans = receipt?.scans ?? [];
  const counts = receipt?.counts ?? [];
  const recount = new Set(receipt?.recount ?? []);
  const undecided = scans.filter((s) => s.status === "proposed");
  const unplaced = undecided.filter((s) => !s.lineId || s.verdict === "ambiguous" || s.verdict === "not_on_bill" || s.verdict === "unread");
  const unsent = presence.filter((p) => p.holdsUnsent);
  const deviceName = (id: string) => devices[id] || (id === "this-pc" || !id ? "This PC" : "a phone");
  const dirtyLines = new Set(lines.filter((line) => drafts[line.lineId]
    && JSON.stringify(drafts[line.lineId]) !== JSON.stringify(seed(line))).map((line) => line.lineId));
  const binderDirty = Boolean(binding && (newMed.molecule || newMed.strength || newMed.pack || newMed.form !== "tablet"
    || newMed.brand !== lines.find((line) => line.lineId === binding)?.medName));
  const hasUnconfirmed = dirtyLines.size > 0 || binderDirty;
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
    // A line nobody is editing here follows what other devices record; a line being
    // edited here keeps the edit, and is flagged if someone else checked it meanwhile.
    const next = { ...draftsRef.current };
    const changedElsewhere: string[] = [];
    for (const l of data.invoice?.lines ?? []) {
      const fresh = seed(l);
      const version = l.version ?? 0;
      const draft = next[l.lineId];
      const untouched = !draft || JSON.stringify(draft) === seeds.current[l.lineId];
      if (l.lineId === confirmedLineId || untouched) {
        const keep = saved[l.lineId];
        next[l.lineId] = l.lineId !== confirmedLineId && keep && keep.version === version ? keep.rows : fresh;
      } else if (versions.current[l.lineId] !== undefined && versions.current[l.lineId] !== version) {
        changedElsewhere.push(l.lineId);
      }
      seeds.current[l.lineId] = JSON.stringify(fresh);
      versions.current[l.lineId] = version;
    }
    draftsRef.current = next;
    setDrafts(next);
    if (changedElsewhere.length) setConflicts((c) => new Set([...c, ...changedElsewhere]));
    if (confirmedLineId) setConflicts((c) => { const n = new Set(c); n.delete(confirmedLineId); return n; });
    runQuery<PresenceView[]>({ name: "receiving.getPresence", params: { receiptId } })
      .then((p) => setPresence(Array.isArray(p.data) ? p.data : []))
      .catch(() => { /* presence is a convenience; the bill works without it */ });
  }, [receiptId]);

  useEffect(() => { load(); }, [load]);

  // The phone's results: scans are already live through the receipt, so they only
  // prompt a reload; a mat slot also tells which mat to show.
  const [matId, setMatId] = useState("");
  const [matTick, setMatTick] = useState(0);
  const { connected: phoneConnected } = useStation("receiving", { receiptId }, (result: StationResult) => {
    if (result.kind === "slot") {
      if (!result.payload.receiptId || result.payload.receiptId === receiptId) {
        if (result.payload.matId) setMatId(result.payload.matId);
        setMatTick((n) => n + 1);
      }
    } else if (result.kind === "receiving") void load();
  }, {
    onNotice: (notice) => {
      if (notice.type !== "MatProgress") return;
      if (typeof notice.matId === "string" && notice.matId) setMatId(notice.matId);
      setMatTick((n) => n + 1);
    },
  });

  // Live: whatever a phone or another PC records on this bill shows here at once.
  useEffect(() => {
    let timer: number | undefined;
    const stop = subscribeChanges([`receipt:${receiptId}`], () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => { void load(); }, 150);
    }, () => { void load(); });
    return () => { window.clearTimeout(timer); stop(); };
  }, [receiptId, load]);

  useEffect(() => {
    listDevices()
      .then((list) => setDevices(Object.fromEntries(list.map((d) => [d.deviceId, d.name]))))
      .catch(() => { /* names are a convenience */ });
  }, []);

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

  function edit(lineId: string, i: number, patch: Partial<BatchDraft>) {
    setDrafts((d) => {
      const rows = [...(d[lineId] ?? [])];
      rows[i] = { ...rows[i], ...patch };
      return { ...d, [lineId]: rows };
    });
  }

  // The everyday split: the line said one batch, the carton holds two.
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
    setBinding(line.lineId);
    setCandidates([]);
    setNewMed({ brand: line.medName, molecule: "", strength: "", form: "tablet", pack: "" });
    try {
      const r = await runQuery<{ candidates: Candidate[] }>({
        name: "inventory.resolveProduct", params: { name: line.medName, threshold: 0.9 },
      });
      setCandidates(r.data.candidates ?? []);
    } catch (e) {
      setMsg(describe(e));
    }
  }

  async function bind(lineId: string, medId: string) {
    if (!receipt?.invoice) return;
    try {
      await sendCommand({
        name: "receiving.bindLine",
        payload: { invoiceId: receipt.invoice.invoiceId, lineId, medId },
        correlation: newCorrelation(),
      });
      setBinding(null);
      await load();
    } catch (e) {
      setMsg(describe(e));
    }
  }

  async function catalogueAndBind(lineId: string) {
    if (!newMed.brand.trim() || !newMed.molecule.trim() || !newMed.strength.trim()) {
      setMsg("A new medicine needs a name, its salt and its strength.");
      return;
    }
    try {
      const r = await sendCommand({
        name: "inventory.catalogueProduct",
        payload: { ...newMed, brand: newMed.brand.trim(), molecule: newMed.molecule.trim(), strength: newMed.strength.trim() },
        correlation: newCorrelation(),
      });
      await bind(lineId, r.result.productId as string);
    } catch (e) {
      setMsg(describe(e));
    }
  }

  async function confirmLine(line: InvoiceLineView) {
    const rows = drafts[line.lineId] ?? [];
    setBusy(true);
    setMsg("");
    try {
      await sendCommand({
        name: "receiving.verifyLine",
        payload: {
          receiptId,
          lineId: line.lineId,
          batches: rows.map((b) => ({
            batchNo: b.batchNo.trim(),
            exp: b.exp,
            mrp: Math.round(Number(b.mrp) * 100),
            receivedQty: Number(b.qty),
          })),
          ...(typeof line.version === "number" ? { baseVersion: line.version } : {}),
        },
        correlation: newCorrelation(),
      });
      await load(line.lineId);
      setMsg(`Checked ${line.medName}.`);
    } catch (e) {
      if (isStale(e)) {
        setConflicts((c) => new Set([...c, line.lineId]));
        await load();
        setMsg(`${line.medName} was checked on another device meanwhile - compare and confirm again.`);
      } else setMsg(describe(e));
    } finally {
      setBusy(false);
    }
  }

  // The line from what the devices recorded: scanned batches and every device's count.
  async function confirmFromDevices(line: InvoiceLineView) {
    setBusy(true);
    setMsg("");
    try {
      const r = await sendCommand({
        name: "receiving.confirmLine",
        payload: { receiptId, lineId: line.lineId, ...(typeof line.version === "number" ? { baseVersion: line.version } : {}) },
        correlation: newCorrelation(),
      });
      await load(line.lineId);
      setMsg(`Checked ${line.medName}: ${r.result.receivedQty} from the devices' counts.`);
    } catch (e) {
      if (isStale(e)) await load();
      setMsg(describe(e));
    } finally {
      setBusy(false);
    }
  }

  async function useScan(scan: ScanView, lineId: string) {
    const line = lines.find((l) => l.lineId === lineId);
    if (!line) return;
    setBusy(true);
    setMsg("");
    try {
      const r = await sendCommand({
        name: "receiving.confirmScan",
        payload: { receiptId, scanId: scan.scanId, lineId, batchNo: scan.batchNo, exp: scan.exp, mrp: scan.mrp || 0 },
        correlation: newCorrelation(),
      });
      // A batch the bill did not name becomes another batch row on the line, for its count.
      const rows = draftsRef.current[lineId] ?? seed(line);
      if (!rows.some((b) => b.batchNo.trim().toUpperCase() === scan.batchNo.trim().toUpperCase())) {
        const next = { ...draftsRef.current, [lineId]: [...rows, { batchNo: scan.batchNo, exp: String(r.result.exp || ""), mrp: rupees(scan.mrp || line.mrp), qty: "0" }] };
        draftsRef.current = next;
        setDrafts(next);
      }
      await load();
      setMsg(`Scan used for ${line.medName}.`);
    } catch (e) {
      setMsg(describe(e));
    } finally {
      setBusy(false);
    }
  }

  async function discardScan(scan: ScanView) {
    setBusy(true);
    setMsg("");
    try {
      await sendCommand({
        name: "receiving.discardScan", payload: { receiptId, scanId: scan.scanId, reason: "set aside on the PC" },
        correlation: newCorrelation(),
      });
      await load();
    } catch (e) {
      setMsg(describe(e));
    } finally {
      setBusy(false);
    }
  }

  function useTheirs(line: InvoiceLineView) {
    const next = { ...draftsRef.current, [line.lineId]: seed(line) };
    draftsRef.current = next;
    setDrafts(next);
    setConflicts((c) => { const n = new Set(c); n.delete(line.lineId); return n; });
  }

  async function checkAllAsBilled() {
    if (busy) return;
    setBusy(true);
    setMsg("");
    try {
      const r = await sendCommand({ name: "receiving.verifyAllAsBilled", payload: { receiptId }, correlation: newCorrelation() });
      const done = ((r.result.verified as string[] | undefined) ?? []).length;
      const skipped = (r.result.skipped as { medName: string; reason: string }[] | undefined) ?? [];
      await load();
      setMsg(`${done} line${done === 1 ? "" : "s"} checked as billed.`
        + (skipped.length ? ` ${skipped.length} need a look: ${skipped.map((s) => `${s.medName || "a line"} (${s.reason})`).join("; ")}.` : ""));
    } catch (e) {
      if (isStale(e)) await load();
      setMsg(describe(e));
    } finally {
      setBusy(false);
    }
  }

  async function accept() {
    if (!canAccept || busy) return;
    setBusy(true);
    setMsg("");
    try {
      const r = await sendCommand({
        name: "receiving.acceptGoods",
        payload: { receiptId, ...(typeof receipt?.version === "number" ? { expectedVersion: receipt.version } : {}) },
        correlation: newCorrelation(),
      });
      try { localStorage.removeItem(draftKey(receiptId)); } catch { /* nothing kept */ }
      onAccepted(((r.result.batches as unknown[]) ?? []).length);
    } catch (e) {
      if (isStale(e)) await load();
      setMsg(describe(e));
    } finally {
      setBusy(false);
    }
  }

  const unbound = lines.filter((l) => !l.medId);
  const unchecked = lines.filter((l) => !l.verified || dirtyLines.has(l.lineId) || recount.has(l.lineId));
  const canAccept = lines.length > 0 && unbound.length === 0 && unchecked.length === 0 && !hasUnconfirmed
    && undecided.length === 0 && unsent.length === 0
    && ["opened", "verifying"].includes(receipt?.status || "");

  return (
    <>
      <div className="dist__overlay" onClick={requestClose} />
      <aside className="drawer drawer--wide rcvck" role="dialog" aria-modal="true" aria-label="Check the goods against the bill" ref={drawer}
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
            <h3 className="rcvck__title">{inv?.invoiceNo || "Checking goods"}</h3>
            <div className="rcvck__sub">{inv?.distributor} &middot; {inv?.date} &middot; <PhoneScannerBadge connected={phoneConnected} /></div>
          </div>
          <button className="btn btn--sm btn--ghost" disabled={busy} onClick={requestClose}>Close</button>
        </div>

        <div className="rcvck__body">
          <MatPanel matId={matId} refreshKey={matTick} lines={lines} scans={scans} busy={busy}
            onUse={(scan, lineId) => useScan(scan, lineId)} onDiscard={(scan) => discardScan(scan)} />

          {presence.length > 0 && (
            <div className="rcvck__presence" role="status">
              On this bill now: {presence.map((p) => {
                const line = lines.find((l) => l.lineId === p.lineId);
                return `${p.name || "a phone"}${line ? ` (${line.medName})` : ""}${p.queued ? ` \u00b7 ${p.queued} not sent yet` : ""}`;
              }).join(" \u00b7 ")}
            </div>
          )}

          {unplaced.length > 0 && (
            <div className="rcvck__unplaced">
              <div className="rcvck__unplacedhd">{unplaced.length} scan{unplaced.length === 1 ? " needs" : "s need"} a line</div>
              {unplaced.map((s) => (
                <div key={s.scanId} className={`rcvck__scan rcvck__scan--${s.verdict}`}>
                  <span>
                    {deviceName(s.deviceId)} read <b>{s.medName || "a strip"}</b>{s.batchNo && <> &middot; batch {s.batchNo}</>}
                    {s.exp && <> &middot; exp {s.exp}</>} &mdash; {s.reason}
                    {s.elsewhere && <> (it is on {s.elsewhere.invoiceNo} from {s.elsewhere.distributor})</>}
                  </span>
                  <span className="rcvck__scanacts">
                    <select aria-label={`Line for scan ${s.batchNo || s.scanId}`} value={placeFor[s.scanId] ?? s.lineId ?? ""}
                      onChange={(e) => setPlaceFor({ ...placeFor, [s.scanId]: e.target.value })}>
                      <option value="">Choose the line&hellip;</option>
                      {(s.choices.length ? lines.filter((l) => s.choices.includes(l.lineId)) : lines).map((l) => (
                        <option key={l.lineId} value={l.lineId}>{l.medName} &middot; {l.batchNo || "no batch"}</option>
                      ))}
                    </select>
                    <button className="btn btn--sm" disabled={busy || !(placeFor[s.scanId] ?? s.lineId) || !s.batchNo || !s.exp}
                      aria-label={`Use scan of ${s.batchNo || "strip"} for the chosen line`}
                      onClick={() => useScan(s, placeFor[s.scanId] ?? s.lineId)}>Use</button>
                    <button className="btn btn--sm btn--ghost" disabled={busy}
                      aria-label={`Discard scan of ${s.batchNo || "strip"}`} onClick={() => discardScan(s)}>Discard</button>
                  </span>
                </div>
              ))}
            </div>
          )}
          {lines.length === 0 && <div className="rcvck__empty">Loading&hellip;</div>}

          {lines.map((l) => {
            const rows = drafts[l.lineId] ?? [];
            const total = rows.reduce((s, b) => s + (Number(b.qty) || 0), 0);
            const short = l.orderedQty - total;
            return (
              <div key={l.lineId} className={"rcvck__line" + (l.verified && !dirtyLines.has(l.lineId) ? " rcvck__line--done" : "")}>
                <div className="rcvck__lhead">
                  <div className="rcvck__med">
                    <b>{l.medName}</b>
                    {l.medId
                      ? <span className="rcvck__bound">{l.matchedBrand || "in your list"}</span>
                      : <button className="rcvck__unbound" onClick={() => openBinder(l)}>
                          not in your medicine list &mdash; say what this is
                        </button>}
                  </div>
                  <div className="rcvck__billsays">
                    Bill: {l.orderedQty} &times; {l.batchNo || "\u2014"} &middot; exp {l.exp || "\u2014"} &middot; MRP {money(l.mrp)}
                  </div>
                </div>

                <div className="rcvck__batchscroll"><table className="rcvck__batches">
                  <thead>
                    <tr>
                      <th>Batch on the strip</th>
                      <th>Expiry</th>
                      <th className="mail__r">MRP</th>
                      <th className="mail__c">Qty</th>
                      <th aria-label="Remove" />
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((b, i) => (
                      <tr key={i}>
                        <td>
                          <input aria-label={`${l.medName} batch ${i + 1}`} disabled={busy} value={b.batchNo} onChange={(e) => edit(l.lineId, i, { batchNo: e.target.value })}
                                 className={b.batchNo && b.batchNo !== l.batchNo ? "rcvck__diff" : ""} />
                        </td>
                        <td>
                          <input aria-label={`${l.medName} expiry ${i + 1}`} disabled={busy} type="date" value={b.exp} onChange={(e) => edit(l.lineId, i, { exp: e.target.value })} />
                        </td>
                        <td className="mail__r">
                          {/* The bill wins on MRP - shown, not editable per strip. */}
                          <span className="rcvck__mrp">{money(Math.round(Number(b.mrp) * 100) || 0)}</span>
                        </td>
                        <td className="mail__c">
                          <input aria-label={`${l.medName} quantity ${i + 1}`} disabled={busy} type="number" min={0} className="rcvck__qty" value={b.qty}
                                 onChange={(e) => edit(l.lineId, i, { qty: e.target.value })} />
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
                </table></div>

                <div className="rcvck__lfoot">
                  <button className="btn btn--sm btn--ghost" disabled={busy} onClick={() => addBatch(l.lineId)}>
                    + Another batch in this line
                  </button>
                  {short !== 0 && (
                    <span className={short > 0 ? "rcvck__short" : "rcvck__over"}>
                      {short > 0 ? `${short} short of the bill` : `${-short} more than billed`}
                    </span>
                  )}
                  <span className="rcvck__spacer" />
                  {recount.has(l.lineId) ? <span className="rcvck__dirty">Recounted after check &mdash; check again</span>
                    : dirtyLines.has(l.lineId) ? <span className="rcvck__dirty">Unconfirmed changes</span>
                    : l.verified && <span className="rcvck__ok">checked</span>}
                  <button className="btn btn--sm btn--primary" disabled={busy} onClick={() => confirmLine(l)}>
                    {l.verified ? "Re-check" : "Confirm"}
                  </button>
                </div>

                {conflicts.has(l.lineId) && (
                  <div className="rcvck__conflict" role="alert">
                    Checked on another device while you were editing:{" "}
                    {l.batches.map((b) => `${b.batchNo} \u00d7 ${b.receivedQty}`).join(", ") || "nothing recorded"}.
                    <button className="btn btn--sm" disabled={busy} onClick={() => useTheirs(l)}>Use theirs</button>
                    <button className="btn btn--sm btn--ghost" disabled={busy}
                      onClick={() => setConflicts((c) => { const n = new Set(c); n.delete(l.lineId); return n; })}>Keep mine</button>
                  </div>
                )}

                {(() => {
                  const lineScans = scans.filter((s) => s.lineId === l.lineId && s.status !== "discarded"
                    && !unplaced.includes(s));
                  const lineCounts = counts.filter((c) => c.lineId === l.lineId);
                  if (!lineScans.length && !lineCounts.length) return null;
                  const counted = lineCounts.reduce((s, c) => s + c.qty, 0);
                  return (
                    <div className="rcvck__devices">
                      {lineScans.map((s) => (
                        <div key={s.scanId} className={`rcvck__scan rcvck__scan--${s.status === "confirmed" ? "done" : s.verdict}`}>
                          <span>
                            {deviceName(s.deviceId)} read <b>{s.batchNo || "no batch"}</b>
                            {s.exp && <> &middot; exp {s.exp}</>}{s.mrp > 0 && <> &middot; MRP {money(s.mrp)}</>}
                            {s.flags.length > 0 && <> &mdash; {s.flags.map((f) => FLAG_TEXT[f] || f).join(", ")}</>}
                          </span>
                          {s.status === "confirmed"
                            ? <span className="rcvck__ok">used</span>
                            : <span className="rcvck__scanacts">
                                <button className="btn btn--sm" disabled={busy || !s.batchNo || !s.exp}
                                  title={!s.exp ? "Expiry not read - type it in the batch row instead" : undefined}
                                  aria-label={`Use scan of ${s.batchNo || "strip"} for ${l.medName}`}
                                  onClick={() => useScan(s, l.lineId)}>Use</button>
                                <button className="btn btn--sm btn--ghost" disabled={busy}
                                  aria-label={`Discard scan of ${s.batchNo || "strip"}`} onClick={() => discardScan(s)}>Discard</button>
                              </span>}
                        </div>
                      ))}
                      {lineCounts.length > 0 && (
                        <div className="rcvck__counts">
                          Counted: {lineCounts.map((c) => `${deviceName(c.deviceId)} ${c.qty}`).join(" \u00b7 ")} (total {counted})
                          <button className="btn btn--sm" disabled={busy} onClick={() => confirmFromDevices(l)}>Confirm from devices</button>
                        </div>
                      )}
                    </div>
                  );
                })()}

                {binding === l.lineId && (
                  <div className="rcvck__binder">
                    <div className="rcvck__binderhd">Which medicine is &ldquo;{l.medName}&rdquo;?</div>
                    {candidates.length > 0 && (
                      <div className="rcvck__cands">
                        {candidates.map((c) => (
                          <button key={c.productId} className="rcvck__cand" onClick={() => bind(l.lineId, c.productId)}>
                            <b>{c.brand}</b>
                            <small>{[c.molecule, c.strength, c.form].filter(Boolean).join(" \u00b7 ")}</small>
                          </button>
                        ))}
                      </div>
                    )}
                    <div className="rcvck__newmed">
                      <div className="rcvck__newmedhd">or add it to your list</div>
                      <div className="rcvck__newmedrow">
                        <label>Name<input value={newMed.brand} onChange={(e) => setNewMed({ ...newMed, brand: e.target.value })} /></label>
                        <label>Salt<input value={newMed.molecule} placeholder="paracetamol" onChange={(e) => setNewMed({ ...newMed, molecule: e.target.value })} /></label>
                        <label>Strength<input value={newMed.strength} placeholder="650mg" onChange={(e) => setNewMed({ ...newMed, strength: e.target.value })} /></label>
                        <label>Form
                          <select value={newMed.form} onChange={(e) => setNewMed({ ...newMed, form: e.target.value })}>
                            {FORMS.map((f) => <option key={f} value={f}>{f}</option>)}
                          </select>
                        </label>
                        <label>Pack<input value={newMed.pack} placeholder="10s" onChange={(e) => setNewMed({ ...newMed, pack: e.target.value })} /></label>
                      </div>
                      <div className="rcvck__binderfoot">
                        <button className="btn btn--sm btn--primary" onClick={() => catalogueAndBind(l.lineId)}>Add &amp; use</button>
                        <button className="btn btn--sm btn--ghost" onClick={() => setBinding(null)}>Cancel</button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {msg && <div className="rcvck__msg">{msg}</div>}

        <div className="rcvck__foot">
          <span className="rcvck__progress">
            {!receipt ? "Loading receipt..." : lines.length === 0 ? "No lines in this receipt." : unbound.length > 0
              ? `${unbound.length} medicine${unbound.length === 1 ? "" : "s"} not in your list yet`
              : unsent.length > 0
                ? `${unsent[0].name || "A phone"} still has ${unsent[0].queued} scan${unsent[0].queued === 1 ? "" : "s"} to send`
              : undecided.length > 0
                ? `${undecided.length} scan${undecided.length === 1 ? " needs" : "s need"} a decision`
              : unchecked.length > 0
                ? `${unchecked.length} line${unchecked.length === 1 ? "" : "s"} left to check`
                : "Every line checked against the goods."}
          </span>
          <button className="btn" disabled={busy || unchecked.length === 0 || dirtyLines.size > 0 || !["opened", "verifying"].includes(receipt?.status || "")}
            title="Take every line that has not been checked exactly as the bill states it" onClick={checkAllAsBilled}>
            Check all as billed
          </button>
          <button className="btn btn--primary" disabled={!canAccept || busy} onClick={accept}>
            Add to stock
          </button>
        </div>
      </aside>
    </>
  );
}
