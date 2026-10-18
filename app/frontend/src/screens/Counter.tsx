import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown, FileText, Save, X } from "lucide-react";
import { StripCamera, type PhoneStrip } from "../components/StripCamera";
import { PhoneScannerBadge } from "../components/PhoneScannerBadge";
import { useStation } from "../hooks/useStation";
import { BillPrintDialog } from "../components/BillPrintDialog";
import { BatchPicker } from "../components/BatchPicker";
import { ShortfallPrompt } from "../components/ShortfallPrompt";
import { RequestLine } from "../components/RequestLine";
import { describeQty, lineFromBase, type SaleUnit } from "../units";
import { newCorrelation, runQuery, sendCommand, type Rejection, type ScanBatchOption, type StripReadResult } from "../ipc";
import type { PaperMode, ShopSettings } from "../printing";
import type {
  BatchRef,
  CounterRow,
  HeldBatch,
  MedView,
  ProductView,
  ResolveResult,
  SaleLineView,
  SaleView,
  SpokenCandidate,
  StationResult,
} from "../types";

const SLOTS = 10;
const BUYLIST_KEY = "rx.buylist.v1";

type AddOptions = { batchId?: string; qty?: number; unit?: SaleUnit };
type PendingBatch = { medicine: MedView; batches: HeldBatch[]; patient?: string; prescriber?: string; options: AddOptions };
type Shortfall = { medicine: MedView; candidate: SpokenCandidate };
const money = (paise: number) => "₹" + (Math.abs(paise) / 100).toFixed(2);
const isScheduled = (schedule: string) => (schedule || "").toLowerCase() === "h1";
const fmtStrength = (strength: string) => (strength || "").replace(/(\d)\s*([a-zA-Z%]+)/, "$1 $2");
const perUnit = (price: number, packSize: number) => price / Math.max(packSize || 1, 1);
const MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function fmtExp(iso?: string | null): string {
  if (!iso) return "—";
  const [year, month] = iso.split("-");
  return `${MONTHS[Number(month)] || month} ${year}`;
}

function shelf(location?: string | null): string {
  return (location || "").replace(/^shelf[-\s]?/i, "").toUpperCase() || "—";
}

function describe(error: unknown): string {
  if (error && typeof error === "object" && "code" in error) {
    const rejection = error as Rejection;
    return `${rejection.code}${rejection.message ? " — " + rejection.message : ""}`;
  }
  return String(error);
}

type BoardSlot = { slot: number; sale: CounterRow | null };
type BuyItem = { productId: string; brand: string; molecule: string; strength: string };

function buildBoard(rows: CounterRow[]): BoardSlot[] {
  const bySlot = new Map<number, CounterRow>();
  const leftovers: CounterRow[] = [];
  for (const row of rows) {
    if (row.counter && row.counter >= 1 && row.counter <= SLOTS && !bySlot.has(row.counter)) bySlot.set(row.counter, row);
    else leftovers.push(row);
  }
  let next = 1;
  for (const row of leftovers) {
    while (next <= SLOTS && bySlot.has(next)) next += 1;
    if (next > SLOTS) break;
    bySlot.set(next, row);
  }
  return Array.from({ length: SLOTS }, (_, index) => ({ slot: index + 1, sale: bySlot.get(index + 1) ?? null }));
}

function FieldIcon({ kind }: { kind: "person" | "search" }) {
  return kind === "person" ? (
    <svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4 4-6 8-6s8 2 8 6" /></svg>
  ) : (
    <svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7" /><path d="m21 21-4-4" /></svg>
  );
}

function PrintIcon() {
  return <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M6 9V3h12v6" /><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2" /><rect x="6" y="14" width="12" height="7" /></svg>;
}

function unitLabel(product: ProductView | null, line: SaleLineView): string {
  if (line.packSize > 1) return line.saleUnit === "strip" ? "strip" : "tab";
  const form = (product?.form || "unit").toLowerCase();
  if (form.includes("syrup") || form.includes("suspension")) return "bottle";
  if (form.includes("injection")) return "vial";
  return "unit";
}

function discountEntry(line: SaleLineView, sale: SaleView | null): { value: number; unit: "₹" | "%"; inherited: boolean } {
  const mode = line.discountMode ?? (line.lineDiscount ? "legacy" : "inherit");
  if (mode === "amount" || (mode === "legacy" && line.lineDiscount > 0)) {
    return { value: (line.discountValue ?? line.lineDiscount) / 100, unit: "₹", inherited: false };
  }
  if (mode === "percent") return { value: (line.discountValue ?? 0) / 100, unit: "%", inherited: false };
  const value = sale?.billDiscountMode === "percent" ? sale.billDiscountValue : line.effectiveDiscountBps ?? 0;
  return { value: value / 100, unit: "%", inherited: true };
}

function CounterDiscountInput({ value, unit, label, className, id, inputRef, onCommit, onPendingChange }: {
  value: number;
  unit: "₹" | "%";
  label: string;
  className?: string;
  id?: string;
  inputRef?: { current: HTMLInputElement | null };
  onCommit: (raw: string) => Promise<boolean>;
  onPendingChange: (pending: boolean) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const draftRef = useRef<string | null>(null);
  const busyRef = useRef(false);
  const mounted = useRef(true);
  const commit = useRef(onCommit);
  const notify = useRef(onPendingChange);
  commit.current = onCommit;
  notify.current = onPendingChange;
  const valid = (raw: string) => !raw.trim() || (/^\d+(?:\.\d{0,2})?$/.test(raw.trim())
    && Number(raw) >= 0 && (unit !== "%" || Number(raw) <= 100));
  const invalid = draft !== null && !valid(draft);

  async function save() {
    const raw = draftRef.current;
    if (busyRef.current || raw === null || !valid(raw)) return;
    busyRef.current = true;
    setSaving(true);
    let succeeded = false;
    try { succeeded = await commit.current(raw); }
    finally {
      busyRef.current = false;
      if (mounted.current) {
        setSaving(false);
        if (draftRef.current === raw) {
          setFailed(!succeeded);
          if (succeeded) {
            draftRef.current = null;
            setDraft(null);
            notify.current(false);
          }
        }
      }
    }
  }

  useEffect(() => {
    if (draft === null || saving || failed || invalid) return;
    const timer = window.setTimeout(() => { void save(); }, 250);
    return () => window.clearTimeout(timer);
  }, [draft, saving, failed, invalid]);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; notify.current(false); };
  }, []);

  return <input id={id} ref={inputRef} className={className} aria-label={label} inputMode="decimal"
    value={draft ?? String(value)} aria-invalid={invalid || failed || undefined} aria-busy={saving || undefined}
    title={invalid ? (unit === "%" ? "Enter 0 to 100" : "Enter 0 or more") : failed ? `${label} not saved` : undefined}
    onFocus={(event) => event.currentTarget.select()} onClick={(event) => event.stopPropagation()}
    onChange={(event) => {
      const raw = event.target.value;
      draftRef.current = raw; setDraft(raw); setFailed(false); notify.current(true);
    }}
    onBlur={() => { void save(); }}
    onKeyDown={(event) => {
      if (event.key === "Enter") { event.preventDefault(); void save(); }
      if (event.key === "Escape" && !busyRef.current) {
        event.preventDefault(); event.stopPropagation();
        draftRef.current = null; setDraft(null); setFailed(false); notify.current(false);
      }
    }} />;
}

export function Counter() {
  const [board, setBoard] = useState<BoardSlot[]>(() => buildBoard([]));
  const [activeId, setActiveId] = useState<string | null>(null);
  const [sale, setSale] = useState<SaleView | null>(null);
  const [batches, setBatches] = useState<Record<string, BatchRef | null>>({});
  const [selectedLineId, setSelectedLineId] = useState<string | null>(null);
  const [selectedProduct, setSelectedProduct] = useState<ProductView | null>(null);
  const [productBatches, setProductBatches] = useState<ScanBatchOption[] | null>(null);
  const [labelDraft, setLabelDraft] = useState("");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<ResolveResult | null>(null);
  const [resultsOpen, setResultsOpen] = useState(false);
  const [highlightedResult, setHighlightedResult] = useState(-1);
  const [picked, setPicked] = useState<MedView | null>(null);
  const [pendingBatch, setPendingBatch] = useState<PendingBatch | null>(null);
  const [shortfall, setShortfall] = useState<Shortfall | null>(null);
  const [pickedRequest, setPickedRequest] = useState<AddOptions | null>(null);
  const [patient, setPatient] = useState("");
  const [prescriber, setPrescriber] = useState("");
  const [discountMode, setDiscountMode] = useState<"amount" | "percent">("amount");
  const [discountDraft, setDiscountDraft] = useState("0");
  const [paymentChoices, setPaymentChoices] = useState<Record<string, "paid" | "udhar">>({});
  const [message, setMessage] = useState("");
  const [bill, setBill] = useState<SaleView | null>(null);
  const [savedBillId, setSavedBillId] = useState<string | null>(null);
  const [printMode, setPrintMode] = useState<PaperMode | undefined>(undefined);
  const [plainPaperEnabled, setPlainPaperEnabled] = useState(false);
  const [savingBill, setSavingBill] = useState(false);
  const savingBillRef = useRef(false);
  const saveCorrelations = useRef<Record<string, string>>({});
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [receiptDetails, setReceiptDetails] = useState<Record<string, { address: string; doctor: string }>>({});
  const printMenu = useRef<HTMLDetailsElement>(null);
  const [scanPending, setScanPending] = useState(false);
  const [discountPending, setDiscountPending] = useState(false);
  const pendingDiscounts = useRef(new Set<string>());
  const updateDiscountPending = useCallback((field: string, pending: boolean) => {
    if (pending) pendingDiscounts.current.add(field);
    else pendingDiscounts.current.delete(field);
    setDiscountPending(pendingDiscounts.current.size > 0);
  }, []);
  const [detailPanel, setDetailPanel] = useState<"totals" | "product" | "camera">("totals");
  const scanPendingRef = useRef(false);
  const updateScanPending = useCallback((pending: boolean) => {
    scanPendingRef.current = pending;
    setScanPending(pending);
    if (pending) setDetailPanel("camera");
  }, []);
  const [buyList, setBuyList] = useState<BuyItem[]>(() => {
    try { return JSON.parse(localStorage.getItem(BUYLIST_KEY) || "[]"); }
    catch { return []; }
  });
  const [phoneStrips, setPhoneStrips] = useState<PhoneStrip[]>([]);
  // With no open bill the counter tells the phones it is idle, so a strip has nowhere to go.
  const receivePhoneScan = (result: StationResult) => {
    if (result.kind !== "counter") return;
    if (!activeId) { setMessage("A phone scan arrived with no open bill and was not added."); return; }
    setPhoneStrips((current) => [...current, { id: result.scanId, result: result.payload }]);
  };
  const { connected: phoneConnected } = useStation(activeId ? "counter" : "idle", { saleId: activeId }, receivePhoneScan);
  useEffect(() => { setPhoneStrips([]); }, [activeId]);
  const phoneStripHandled = useCallback((id: string) => setPhoneStrips((current) => current.filter((item) => item.id !== id)), []);
  const debounce = useRef<number | undefined>(undefined);
  const searchSequence = useRef(0);
  const resultsOpenIntent = useRef(false);
  const booted = useRef(false);
  const searchInput = useRef<HTMLInputElement>(null);
  const discountInput = useRef<HTMLInputElement>(null);
  const searchArea = useRef<HTMLDivElement>(null);
  const lineQuantityInputs = useRef<Record<string, HTMLInputElement | null>>({});
  const billScroll = useRef<HTMLDivElement>(null);
  const billRows = useRef<Record<string, HTMLTableRowElement | null>>({});
  const resultScroll = useRef<HTMLDivElement>(null);
  const resultRows = useRef<Record<number, HTMLButtonElement | null>>({});
  const removingLine = useRef(false);
  const choosingMedicine = useRef(false);
  const paymentChoice = activeId ? paymentChoices[activeId] ?? null : null;

  useEffect(() => { localStorage.setItem(BUYLIST_KEY, JSON.stringify(buyList)); }, [buyList]);

  useEffect(() => {
    let mounted = true;
    runQuery<ShopSettings>({ name: "printing.getSettings", params: {} }).then(response => {
      if (mounted) setPlainPaperEnabled(Boolean(response.data?.printing?.plainPaperEnabled));
    }).catch(() => {});
    return () => { mounted = false; };
  }, []);

  useEffect(() => { setPendingBatch(null); setShortfall(null); setPickedRequest(null); }, [activeId]);

  useEffect(() => () => {
    window.clearTimeout(debounce.current);
    searchSequence.current += 1;
  }, []);

  useEffect(() => {
    if (!resultsOpen || highlightedResult < 0) return;
    const viewport = resultScroll.current;
    const option = resultRows.current[highlightedResult];
    if (!viewport || !option) return;
    const bounds = viewport.getBoundingClientRect();
    const optionBounds = option.getBoundingClientRect();
    if (optionBounds.top < bounds.top) viewport.scrollTop += optionBounds.top - bounds.top;
    else if (optionBounds.bottom > bounds.top + viewport.clientHeight) {
      viewport.scrollTop += optionBounds.bottom - bounds.top - viewport.clientHeight;
    }
  }, [highlightedResult, resultsOpen, results]);

  useEffect(() => {
    function dismissResults(event: PointerEvent) {
      if (!searchArea.current?.contains(event.target as Node)) {
        resultsOpenIntent.current = false;
        setResultsOpen(false);
      }
    }
    window.addEventListener("pointerdown", dismissResults);
    return () => window.removeEventListener("pointerdown", dismissResults);
  }, []);

  const loadBoard = useCallback(async (): Promise<CounterRow[]> => {
    const response = await runQuery<CounterRow[]>({ name: "sale.getCounters", params: {} });
    setBoard(buildBoard(response.data));
    return response.data;
  }, []);

  const refreshSale = useCallback(async (saleId: string) => {
    const response = await runQuery<SaleView | null>({ name: "sale.getSale", params: { id: saleId } });
    const next = response.data;
    setSale(next);
    setLabelDraft(next?.label ?? "");
    setDiscountMode(next?.billDiscountMode ?? "amount");
    setDiscountDraft(next ? String(next.billDiscountValue / 100) : "0");
    setSelectedLineId((current) => next?.lines.some((line) => line.lineId === current)
      ? current
      : next?.lines[0]?.lineId ?? null);

    const pairs = await Promise.all((next?.lines ?? []).map(async (line): Promise<[string, BatchRef | null]> => {
      if (!line.batchId) return [line.lineId, null];
      try {
        const batch = await runQuery<BatchRef | null>({ name: "inventory.getBatch", params: { id: line.batchId } });
        return [line.lineId, batch.data];
      } catch {
        return [line.lineId, null];
      }
    }));
    setBatches(Object.fromEntries(pairs));
  }, []);

  const showSale = useCallback(async (saleId: string) => {
    window.clearTimeout(debounce.current);
    searchSequence.current += 1;
    setActiveId(saleId);
    setResults(null);
    setHighlightedResult(-1);
    resultsOpenIntent.current = false;
    setResultsOpen(false);
    setQuery("");
    setPicked(null);
    await refreshSale(saleId);
  }, [refreshSale]);

  const stashActive = useCallback(async () => {
    if (!activeId) return;
    const current = board.map((slot) => slot.sale).find((row) => row?.saleId === activeId) ?? null;
    const empty = current ? current.itemCount === 0 : (!sale || sale.lines.length === 0);
    await sendCommand({
      name: empty ? "sale.void" : "sale.park",
      payload: empty ? { saleId: activeId, reason: "empty counter" } : { saleId: activeId },
      correlation: newCorrelation(),
    });
  }, [activeId, board, sale]);

  const openNextFree = useCallback(async (rows: CounterRow[]) => {
    const used = new Set(buildBoard(rows).filter((slot) => slot.sale).map((slot) => slot.slot));
    let free = 1;
    while (free <= SLOTS && used.has(free)) free += 1;
    if (free > SLOTS) { setActiveId(null); setSale(null); return; }
    const response = await sendCommand({
      name: "sale.start",
      payload: { counter: free, label: null },
      correlation: newCorrelation(),
    });
    await showSale(String(response.result.saleId));
    await loadBoard();
  }, [loadBoard, showSale]);

  const openCounter = useCallback(async (slot: number) => {
    if (savingBillRef.current) return;
    if (pendingDiscounts.current.size) { setMessage("Wait for the bill amount to update."); return; }
    if (scanPendingRef.current) { setMessage("Resolve or cancel the pending scan first."); return; }
    await stashActive();
    const response = await sendCommand({
      name: "sale.start",
      payload: { counter: slot, label: null },
      correlation: newCorrelation(),
    });
    await showSale(String(response.result.saleId));
    await loadBoard();
  }, [loadBoard, showSale, stashActive, scanPending]);

  const switchTo = useCallback(async (row: CounterRow) => {
    if (savingBillRef.current) return;
    if (row.saleId === activeId) return;
    if (pendingDiscounts.current.size) { setMessage("Wait for the bill amount to update."); return; }
    if (scanPendingRef.current) { setMessage("Resolve or cancel the pending scan first."); return; }
    try {
      await stashActive();
      await sendCommand({ name: "sale.resume", payload: { saleId: row.saleId }, correlation: newCorrelation() });
      await showSale(row.saleId);
      await loadBoard();
    } catch (error) {
      setMessage(describe(error));
    }
  }, [activeId, loadBoard, showSale, stashActive, scanPending]);

  useEffect(() => {
    if (booted.current) return;
    booted.current = true;
    (async () => {
      const rows = await loadBoard();
      const open = rows.find((row) => row.status === "open");
      if (open) await showSale(open.saleId);
      else await openNextFree(rows);
    })().catch((error) => setMessage("backend not reachable: " + describe(error)));
  }, [loadBoard, openNextFree, showSale]);

  const selectedLine = sale?.lines.find((line) => line.lineId === selectedLineId) ?? sale?.lines[0] ?? null;
  const selectedBatch = selectedLine ? batches[selectedLine.lineId] ?? null : null;

  useEffect(() => {
    let cancelled = false;
    setSelectedProduct(null);
    setProductBatches(null);
    if (!selectedLine?.medId) return;
    Promise.all([
      runQuery<ProductView | null>({ name: "inventory.getProduct", params: { id: selectedLine.medId } }),
      runQuery<ScanBatchOption[]>({ name: "inventory.getProductBatches", params: { medId: selectedLine.medId } }),
    ]).then(([product, stock]) => {
      if (!cancelled) { setSelectedProduct(product.data); setProductBatches(stock.data); }
    }).catch(() => { if (!cancelled) setMessage("Could not load the selected product's stock details."); });
    return () => { cancelled = true; };
  }, [selectedLine?.medId, activeId]);

  function onSearch(value: string) {
    setQuery(value);
    setPicked(null);
    setResults(null);
    setHighlightedResult(-1);
    resultsOpenIntent.current = Boolean(value.trim());
    setResultsOpen(Boolean(value.trim()));
    window.clearTimeout(debounce.current);
    const sequence = ++searchSequence.current;
    debounce.current = window.setTimeout(async () => {
      if (!value.trim()) { setResults(null); resultsOpenIntent.current = false; setResultsOpen(false); return; }
      try {
        const response = await runQuery<ResolveResult>({ name: "search.resolve", params: { q: value } });
        if (sequence === searchSequence.current) {
          setResults(response.data);
          if (resultsOpenIntent.current) setResultsOpen(true);
        }
      } catch (error) {
        setMessage(describe(error));
      }
    }, 150);
  }

  async function chooseMedicine(medicine: MedView) {
    if (choosingMedicine.current) return;
    if (!medicine.inStock) { setMessage(`${medicine.brand} is not on your rack`); return; }
    window.clearTimeout(debounce.current);
    searchSequence.current += 1;
    resultsOpenIntent.current = false;
    setResultsOpen(false);
    setHighlightedResult(-1);
    if (isScheduled(medicine.schedule)) {
      setPicked(medicine);
      setQuery(medicine.brand);
      setResults(null);
      resultsOpenIntent.current = false;
      setResultsOpen(false);
      return;
    }
    choosingMedicine.current = true;
    try { await addMedicine(medicine); }
    finally { choosingMedicine.current = false; }
  }

  async function addMedicine(medicine: MedView, enteredPatient?: string, enteredPrescriber?: string, options: AddOptions = {}) {
    if (!activeId) return;
    if (isScheduled(medicine.schedule) && (!enteredPatient || !enteredPrescriber)) {
      setPicked(medicine);
      setMessage("patient and prescriber are required for this scheduled medicine");
      return;
    }
    try {
      // The batch handed over is the batch that leaves stock, so it is never defaulted:
      // one batch on the shelf is implied, more than one has to be chosen.
      let batchId = options.batchId;
      if (!batchId) {
        // the same batch received on two bills is one batch here (its lots are drawn from earliest expiry first)
        const held = (await runQuery<HeldBatch[]>({ name: "inventory.getProductBatches", params: { medId: medicine.productId, merge: true } })).data;
        if (!Array.isArray(held) || held.length === 0) { setMessage(`${medicine.brand} has no saleable batch`); return; }
        if (held.length > 1) {
          setPendingBatch({ medicine, batches: held, patient: enteredPatient, prescriber: enteredPrescriber, options });
          setMessage(`${medicine.brand}: choose the batch`);
          return;
        }
        batchId = held[0].batchId;
      }
      setPendingBatch(null);
      const unit = options.unit ?? (medicine.packSize > 1 ? "strip" : "unit");
      if (!isScheduled(medicine.schedule)) {
        // a quantity larger than the first lot of the batch holds spills into the next lot of the same batch
        const asked = options.qty ?? 1;
        const base = unit === "strip" ? asked * medicine.packSize : asked;
        const split = (await runQuery<{ parts: { batchId: string; qty: number }[]; short: number } | null>({
          name: "inventory.allocateBatch", params: { batchId, qty: base } })).data;
        if (split?.parts && split.parts.length > 1) {
          const parts = split.parts.map((part, index) => ({ ...part, qty: index === split.parts.length - 1 ? part.qty + split.short : part.qty }));
          await addLinesTogether(medicine, parts.map((part) => ({ batchId: part.batchId, ...lineFromBase(part.qty, medicine.packSize, unit === "strip") })),
            split.short > 0 ? " \u00b7 record was short: count this shelf" : " \u00b7 from two lots of the same batch");
          setQuery("");
          return;
        }
      }
      const response = await sendCommand({
        name: "sale.addLine",
        payload: {
          saleId: activeId,
          medId: medicine.productId,
          batchId,
          qty: options.qty ?? 1,
          unit,
          patient: enteredPatient,
          prescriber: enteredPrescriber,
        },
        correlation: newCorrelation(),
      });
      const lineId = String(response.result.lineId);
      setMessage(`added ${medicine.brand} · ${describeQty(options.qty ?? 1, unit, medicine.packSize)}`);
      setQuery("");
      setResults(null);
      resultsOpenIntent.current = false;
      setResultsOpen(false);
      setPicked(null);
      setPickedRequest(null);
      setPatient("");
      setPrescriber("");
      await refreshSale(activeId);
      setSelectedLineId(lineId);
      await loadBoard();
      window.requestAnimationFrame(() => {
        const input = lineQuantityInputs.current[lineId];
        input?.focus();
        input?.select();
      });
    } catch (error) {
      setMessage("rejected: " + describe(error));
    }
  }

  /** Several batches of one medicine from one request ("five from 2405, five from 2411"):
   *  all the lines go on the bill together or none does. */
  async function addLinesTogether(medicine: MedView, lines: { batchId: string; qty: number; unit: SaleUnit }[], note = "") {
    if (!activeId) return;
    try {
      setPendingBatch(null);
      setShortfall(null);
      const response = await sendCommand({
        name: "sale.addLines",
        payload: { saleId: activeId, lines: lines.map((line) => ({ medId: medicine.productId, ...line })) },
        correlation: newCorrelation(),
      });
      const added = (response.result.lines as { lineId: string }[]) ?? [];
      setMessage(`added ${medicine.brand} · ${lines.map((line) => describeQty(line.qty, line.unit, medicine.packSize)).join(" + ")}${note}`);
      setQuery("");
      await refreshSale(activeId);
      if (added.length) setSelectedLineId(added[added.length - 1].lineId);
      await loadBoard();
    } catch (error) {
      setMessage("rejected: " + describe(error));
    }
  }

  /** What a typed or spoken request means for this medicine, acted on without a confirmation step:
   *  the quantity is converted once, by the system, and a batch is never chosen for the pharmacist. */
  async function applySpoken(candidate: SpokenCandidate) {
    const medicine: MedView = {
      productId: candidate.productId, brand: candidate.brand, molecule: candidate.molecule, strength: candidate.strength,
      form: candidate.form, schedule: candidate.schedule, packSize: candidate.packSize, inStock: candidate.inStock, bestBatch: null,
    };
    const plan = candidate.plan;
    if (plan.state === "unit_error") { setMessage(`${candidate.brand}: ${plan.error}`); return; }
    if (isScheduled(medicine.schedule)) {
      if (plan.lines.length !== 1) { setMessage("Scheduled medicines are entered one batch at a time"); return; }
      const line = plan.lines[0];
      setPicked(medicine);
      setQuery(medicine.brand);
      setPickedRequest({ qty: line.qty, unit: line.unit, batchId: line.batchId ?? undefined });
      setMessage("patient and prescriber are required for this scheduled medicine");
      return;
    }
    if (plan.state === "ready") {
      if (plan.lines.length === 1) {
        const line = plan.lines[0];
        await addMedicine(medicine, undefined, undefined, { batchId: line.batchId ?? undefined, qty: line.qty, unit: line.unit });
      } else {
        await addLinesTogether(medicine, plan.lines.map((line) => ({ batchId: line.batchId as string, qty: line.qty, unit: line.unit })));
      }
      if (!candidate.packKnown && candidate.packSize > 1) {
        setMessage((current) => `${current} · pack size not recorded, assuming ${candidate.packSize} tabs per strip`);
      }
      return;
    }
    if (plan.state === "short") { setShortfall({ medicine, candidate }); setMessage(`${candidate.brand}: not enough in that batch`); return; }
    if (plan.lines.length > 1) { setMessage("Say the batch for each quantity"); return; }
    const first = plan.lines[0];
    if (plan.state === "unknown") setMessage(`Batch ${first.batchHeard} is not on the shelf for ${candidate.brand} - choose one`);
    await addMedicine(medicine, undefined, undefined, { qty: first.qty, unit: first.unit });
  }

  /** A scanned strip goes onto the open counter by itself — the strip names the
   *  medicine, so nothing has to be searched for first. It lands as the batch that
   *  was physically read rather than the one FEFO would have guessed, which is the
   *  whole point of reading it. Scanning the same strip again counts up. */
  const putScannedBatchOnBill = useCallback(async (result: StripReadResult, scannedMedId: string) => {
    if (!activeId || !scannedMedId || !result.batchId) throw new Error("No open counter or verified batch.");
    if (result.resolution !== "manual" && (result.verdict !== "confident" || !result.medVerified || result.expiryAgrees !== "yes")) {
      throw new Error("Resolve this scan before adding it to the bill.");
    }
    try {
      let packSize = sale?.lines.find((line) => line.medId === scannedMedId)?.packSize;
      if (packSize === undefined) {
        const product = await runQuery<ProductView | null>({ name: "inventory.getProduct", params: { id: scannedMedId } });
        packSize = product.data?.packSize ?? 1;
      }
      await sendCommand({
        name: "sale.addLine",
        payload: {
          saleId: activeId,
          medId: scannedMedId,
          batchId: result.batchId,
          qty: 1,
          unit: packSize > 1 ? "strip" : "unit",
          patient: result.manualVerification?.patient,
          prescriber: result.manualVerification?.prescriber,
        },
        correlation: newCorrelation(),
      });
    } catch (error) {
      setMessage("scan rejected: " + describe(error));
      throw new Error(describe(error));
    }
    try {
      await refreshSale(activeId);
      await loadBoard();
      setMessage(`added ${result.medName || "strip"} · batch ${result.batchNo}`);
    } catch {
      setMessage("Item added. Reload this bill to refresh its display; do not scan it again.");
    }
  }, [activeId, sale, refreshSale, loadBoard]);

  async function commitLabel() {
    if (!activeId) return;
    const next = labelDraft.trim();
    if (next === (sale?.label ?? "")) return;
    try {
      await sendCommand({ name: "sale.relabel", payload: { saleId: activeId, label: next }, correlation: newCorrelation() });
      await refreshSale(activeId);
      await loadBoard();
    } catch (error) {
      setMessage(describe(error));
    }
  }

  async function mutateLine(name: string, payload: Record<string, unknown>) {
    if (!activeId) return false;
    try {
      await sendCommand({ name, payload: { saleId: activeId, ...payload }, correlation: newCorrelation() });
      await refreshSale(activeId);
      await loadBoard();
      return true;
    } catch (error) {
      setMessage("rejected: " + describe(error));
      return false;
    }
  }

  async function setLineQuantity(line: SaleLineView, displayQty: number, unit: "strip" | "tab" | "unit") {
    await mutateLine("sale.setLineQuantity", { lineId: line.lineId, qty: Math.max(1, displayQty), unit });
  }

  async function commitLineQuantity(line: SaleLineView, raw: string) {
    const next = Number(raw);
    if (!Number.isInteger(next) || next < 1) {
      const input = lineQuantityInputs.current[line.lineId];
      if (input) input.value = String(line.displayQty);
      setMessage("quantity must be a whole number of 1 or more");
      return;
    }
    if (next !== line.displayQty) await setLineQuantity(line, next, line.saleUnit);
  }

  async function toggleLineUnit(line: SaleLineView) {
    const raw = lineQuantityInputs.current[line.lineId]?.value ?? String(line.displayQty);
    const parsed = Number(raw);
    const quantity = Number.isInteger(parsed) && parsed >= 1 ? parsed : line.displayQty;
    await setLineQuantity(line, quantity, line.saleUnit === "strip" ? "tab" : "strip");
  }

  async function commitLineDiscount(line: SaleLineView, raw: string) {
    if (!raw.trim()) {
      if (!discountEntry(line, sale).inherited) return mutateLine("sale.setLineDiscount", { lineId: line.lineId, mode: "inherit" });
      return true;
    }
    const parsed = Number(raw);
    const entry = discountEntry(line, sale);
    if (!Number.isFinite(parsed) || parsed < 0 || (entry.unit === "%" && parsed > 100)) {
      setMessage("Enter a discount from 0 to 100 percent.");
      return false;
    }
    const value = Math.round(parsed * 100);
    if (parsed === entry.value) return true;
    return mutateLine("sale.setLineDiscount", { lineId: line.lineId,
      mode: entry.unit === "%" ? "percent" : "amount", value, amount: entry.unit === "₹" ? value : 0 });
  }

  async function removeLine(line: SaleLineView | null) {
    if (!line || removingLine.current) return;
    if (line.scheduled) { setMessage("This medicine is tied to its H1 register entry."); return; }
    if (pendingDiscounts.current.size) { setMessage("Wait for the bill amount to update."); return; }
    const currentLines = sale?.lines ?? [];
    const index = currentLines.findIndex((item) => item.lineId === line.lineId);
    const remaining = currentLines.filter((item) => item.lineId !== line.lineId);
    const next = remaining[Math.min(Math.max(index, 0), remaining.length - 1)];
    removingLine.current = true;
    try {
      if (await mutateLine("sale.removeLine", { lineId: line.lineId })) {
        setSelectedLineId(next?.lineId ?? null);
        setMessage(`Removed ${line.medName}.`);
        window.requestAnimationFrame(() => {
          if (next) focusBillLine(next.lineId);
          else searchInput.current?.focus();
        });
      }
    } finally { removingLine.current = false; }
  }

  async function commitBillDiscount(mode = discountMode, raw = discountDraft) {
    if (!activeId) return false;
    const parsed = Number(raw);
    if (!Number.isFinite(parsed) || parsed < 0 || (mode === "percent" && parsed > 100)) return false;
    const value = Math.max(0, Math.round(parsed * 100));
    try {
      await sendCommand({
        name: "sale.setBillDiscount",
        payload: { saleId: activeId, mode, value },
        correlation: newCorrelation(),
      });
      await refreshSale(activeId);
      await loadBoard();
      return true;
    } catch (error) {
      setMessage("rejected: " + describe(error));
      return false;
    }
  }

  async function changeDiscountMode(mode: "amount" | "percent") {
    if (mode === discountMode) return;
    setDiscountMode(mode);
    setDiscountDraft("0");
    await commitBillDiscount(mode, "0");
  }

  async function commitAdjustment(raw: string) {
    const parsed = Number(raw);
    if (!activeId || !Number.isFinite(parsed) || parsed < 0) return false;
    const amount = Math.round(parsed * 100);
    if (amount === (sale?.adjustment ?? 0)) return true;
    return mutateLine("sale.setAdjustment", { amount });
  }

  function selectPayment(method: "paid" | "udhar") {
    if (!activeId) return;
    setPaymentChoices((current) => ({ ...current, [activeId]: method }));
  }

  async function printBill(mode?: PaperMode, saveOnly = false) {
    if (savingBillRef.current) return;
    if (pendingDiscounts.current.size) { setMessage("Wait for the bill amount to update."); return; }
    if (scanPendingRef.current) { setMessage("Resolve or cancel the pending scan before printing."); return; }
    if (!activeId || !sale || sale.lines.length === 0) { setMessage("nothing to settle"); return; }
    const saleId = activeId;
    const method = paymentChoice ?? "paid";
    setPaymentChoices((current) => ({ ...current, [saleId]: method }));
    savingBillRef.current = true;
    setSavingBill(true);
    if (printMenu.current) printMenu.current.open = false;
    try {
      const snapshot = sale;
      saveCorrelations.current[saleId] ??= newCorrelation();
      const response = await sendCommand({ name: "sale.settle", payload: { saleId, method, saveOnly: true,
        customerName: labelDraft.trim(), customerAddress: receiptDetails[saleId]?.address || "",
        prescriber: receiptDetails[saleId]?.doctor || "" }, correlation: saveCorrelations.current[saleId] });
      const billNo = String(response.result.billNo || saleId);
      setBill({ ...snapshot, billNo, method, status: "settled", total: Number(response.result.total) });
      if (!saveOnly) { setPrintMode(mode); setSavedBillId(saleId); }
      const extra = response.result.udharBalance !== undefined ? ` · udhaar ${money(Number(response.result.udharBalance))}` : "";
      const unverified = (response.result.unverified as { medName: string; batchNo: string }[] | undefined) ?? [];
      const unchecked = unverified.length
        ? ` · ${unverified.map((u) => `${u.medName} batch ${u.batchNo}`).join(", ")} not checked against the goods yet — check it first if the customer wants a printed bill`
        : "";
      setMessage(`Bill ${billNo} saved · ${money(Number(response.result.total))}${extra}${unchecked}`);
      setPaymentChoices((current) => {
        const next = { ...current };
        delete next[saleId];
        return next;
      });
      try {
        const rows = await loadBoard();
        await openNextFree(rows);
      } catch { setMessage(`Bill ${billNo} is saved. Open Bills to print it; refresh Sales to continue.`); }
    } catch (error) {
      setMessage("rejected: " + describe(error));
    } finally {
      savingBillRef.current = false;
      setSavingBill(false);
    }
  }

  function addToBuyList(medicine: MedView) {
    setBuyList((current) => current.some((item) => item.productId === medicine.productId)
      ? current
      : [...current, { productId: medicine.productId, brand: medicine.brand, molecule: medicine.molecule, strength: medicine.strength }]);
    setMessage(`${medicine.brand} added to today’s buy list`);
  }

  function focusBillLine(lineId: string) {
    setSelectedLineId(lineId);
    const row = billRows.current[lineId];
    const viewport = billScroll.current;
    if (!row || !viewport) return;
    row.focus({ preventScroll: true });
    const rowBounds = row.getBoundingClientRect();
    const viewportBounds = viewport.getBoundingClientRect();
    const headerHeight = viewport.querySelector("thead")?.getBoundingClientRect().height ?? 0;
    const visibleTop = viewportBounds.top + headerHeight;
    const visibleBottom = viewportBounds.top + viewport.clientHeight;
    if (rowBounds.top < visibleTop) viewport.scrollTop += rowBounds.top - visibleTop;
    else if (rowBounds.bottom > visibleBottom) viewport.scrollTop += rowBounds.bottom - visibleBottom;
  }

  useEffect(() => {
    function onKeyDown(event: globalThis.KeyboardEvent) {
      if (event.defaultPrevented) return;
      if (savedBillId || detailsOpen) return;
      if (event.key === "F2") {
        event.preventDefault(); searchInput.current?.focus(); searchInput.current?.select();
      } else if (event.key === "F4") {
        event.preventDefault();
        setDetailPanel("totals");
        window.requestAnimationFrame(() => {
          discountInput.current?.focus();
          discountInput.current?.select();
        });
      } else if (event.key === "F6") {
        event.preventDefault(); setDetailPanel("totals"); selectPayment("paid");
      } else if (event.key === "F8") {
        event.preventDefault(); setDetailPanel("totals"); selectPayment("udhar");
      } else if (event.key === "F10") {
        event.preventDefault(); void printBill();
      } else if (event.key === "Escape") {
        resultsOpenIntent.current = false; setResultsOpen(false); setHighlightedResult(-1); setPicked(null); setPickedRequest(null); searchInput.current?.focus();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  const activeSlot = board.find((slot) => slot.sale?.saleId === activeId)?.slot ?? sale?.counter ?? null;
  const exact = results?.exact ?? [];
  const onRack = exact.filter((medicine) => medicine.inStock);
  const offRack = exact.filter((medicine) => !medicine.inStock);
  const substitute = results?.substitute ?? null;
  const substituteOnRack = substitute?.candidates.filter((medicine) => medicine.inStock) ?? [];
  const searchChoices = [...onRack, ...substituteOnRack];
  const searched = query.trim().length > 0;
  const showingResults = searched && Boolean(results) && resultsOpen;
  const noResults = searched && onRack.length === 0 && offRack.length === 0 && (!substitute || substitute.candidates.length === 0);
  const productMeta = selectedProduct ? `${selectedProduct.molecule} ${fmtStrength(selectedProduct.strength)}`.trim() : "No product selected";
  const totalStock = productBatches?.reduce((total, batch) => total + batch.qty, 0);
  const purchaseUnit = selectedLine && selectedLine.packSize > 1 ? "strip" : "pack";
  const purchaseKnown = selectedBatch?.purchaseRateKnown ?? Boolean(selectedBatch?.purchaseRate);
  const costTitle = selectedBatch?.purchaseGstBps != null
    ? `Invoice rate plus ${selectedBatch.purchaseGstBps / 100}% recorded GST per ${purchaseUnit}. Before tax credit or other unrecorded adjustments; not a profit or minimum selling price.`
    : `Whole-${purchaseUnit} invoice cost including GST cannot be calculated until GST is recorded. No tax rate or tax-credit scheme is assumed.`;

  return (
    <div className="billing">
      <div className="billing__board" aria-label="Counters">
        {board.map(({ slot, sale: row }) => row ? (
          <button key={slot} className={`billing__counter billing__counter--busy${row.saleId === activeId ? " is-active" : ""}`} onClick={() => switchTo(row)}>
            <span className="billing__countername">{row.label || `Counter ${slot}`}</span>
            <span className="billing__countertotal">{money(row.total)}</span>
          </button>
        ) : (
          <button key={slot} className="billing__counter billing__counter--free" onClick={() => openCounter(slot)}>
            <span className="billing__countername">Counter {slot}</span>
            <span className="billing__counteropen">+ open</span>
          </button>
        ))}
      </div>

      <div className="billing__entrywrap" ref={searchArea}>
        <div className="billing__entry">
          <span className="billing__badge"><b>{activeSlot ?? "—"}</b><span>Counter</span></span>
          <label className="billing__field billing__field--name">
            <FieldIcon kind="person" />
            <input aria-label="Order name or note" placeholder="name or note" value={labelDraft} onChange={(event) => setLabelDraft(event.target.value)} onBlur={commitLabel} onKeyDown={(event) => { if (event.key === "Enter") event.currentTarget.blur(); }} />
          </label>
          <label className="billing__field billing__field--search">
            <FieldIcon kind="search" />
            <input
              ref={searchInput}
              autoFocus
              aria-label="Find medicine"
              role="combobox"
              aria-autocomplete="list"
              aria-expanded={showingResults}
              aria-controls={showingResults ? "medicine-results" : undefined}
              aria-activedescendant={showingResults && searchChoices[highlightedResult] ? `medicine-option-${highlightedResult}` : undefined}
              placeholder="add a medicine — type brand or salt"
              value={query}
              onChange={(event) => onSearch(event.target.value)}
              onFocus={() => { if (query.trim() && results) { resultsOpenIntent.current = true; setResultsOpen(true); } }}
              onKeyDown={(event) => {
                if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.nativeEvent.isComposing) return;
                if ((event.key === "ArrowDown" || event.key === "ArrowUp") && query.trim() && !picked) {
                  event.preventDefault();
                  if (!searchChoices.length) return;
                  resultsOpenIntent.current = true;
                  setResultsOpen(true);
                  const current = showingResults ? highlightedResult : -1;
                  const next = current < 0 ? (event.key === "ArrowDown" ? 0 : searchChoices.length - 1)
                    : Math.max(0, Math.min(searchChoices.length - 1, current + (event.key === "ArrowDown" ? 1 : -1)));
                  setHighlightedResult(next);
                  return;
                }
                if ((event.key === "ArrowDown" || event.key === "ArrowUp") && !query.trim() && !picked
                    && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey && sale?.lines.length) {
                  event.preventDefault();
                  focusBillLine(selectedLine?.lineId ?? sale.lines[0].lineId);
                  return;
                }
                if (event.key !== "Enter") return;
                event.preventDefault();
                if (picked) void addMedicine(picked, patient, prescriber, pickedRequest ?? {});
                else if (showingResults && searchChoices.length) void chooseMedicine(searchChoices[highlightedResult] ?? searchChoices[0]);
              }}
            />
          </label>
          <RequestLine disabled={!activeId} onMessage={setMessage} onChoose={(candidate) => { void applySpoken(candidate); }} />
          <div className="billing__printcontrols">
            <button className="billing__print" title={discountPending ? "Updating amount" : scanPending ? "Resolve or cancel the pending scan" : "Save bill, assign number and print"} disabled={!sale?.lines.length || scanPending || discountPending || savingBill} onClick={() => printBill()}><PrintIcon />{savingBill ? "Saving..." : "Print"}</button>
            <details className="billing__printmenu" ref={printMenu}><summary aria-label="Bill options" title="Bill options"><ChevronDown size={16} /></summary>
              <div><button disabled={!sale?.lines.length || savingBill || scanPending || discountPending} onClick={() => printBill(undefined, true)}><Save size={15} />Save bill only</button>
                {plainPaperEnabled && <button disabled={!sale?.lines.length || savingBill || scanPending || discountPending} onClick={() => printBill("plain")}><PrintIcon />Plain Paper</button>}
                <button disabled={!activeId || savingBill} onClick={() => { setDetailsOpen(true); if (printMenu.current) printMenu.current.open = false; }}><FileText size={15} />Customer details</button>
                <a href="#/bills"><FileText size={15} />Saved bills</a>
              </div>
            </details>
          </div>
        </div>

        {searched && results && resultsOpen && (
          <div id="medicine-results" className="billing__results" role="listbox" aria-label="Medicine results" ref={resultScroll}>
            {onRack.length > 0 && <section className="billing__resultgroup">
              <h4>On your rack now</h4>
              {onRack.map((medicine, index) => <button key={medicine.productId} id={`medicine-option-${index}`}
                ref={(element) => { resultRows.current[index] = element; }} role="option" aria-selected={highlightedResult === index}
                tabIndex={-1} className="billing__result" onMouseEnter={() => setHighlightedResult(index)}
                onMouseDown={(event) => event.preventDefault()} onClick={() => void chooseMedicine(medicine)}>
                <span><b>{medicine.brand}</b><small>{medicine.molecule} {fmtStrength(medicine.strength)}</small></span>
                <span className="billing__resultmeta"><b>{money(medicine.bestBatch?.mrp ?? 0)}{medicine.packSize > 1 ? "/strip" : ""}</b><small>{medicine.packSize > 1 ? `${money(perUnit(medicine.bestBatch?.mrp ?? 0, medicine.packSize))}/tab · ` : ""}Shelf {shelf(medicine.bestBatch?.locationId)} · {medicine.bestBatch?.qty ?? 0} left</small></span>
              </button>)}
            </section>}
            {substitute && substituteOnRack.length > 0 && <section className="billing__resultgroup billing__resultgroup--sub">
              <h4>Same salt, other brand</h4>
              {substituteOnRack.map((medicine, index) => <button key={medicine.productId} id={`medicine-option-${onRack.length + index}`}
                ref={(element) => { resultRows.current[onRack.length + index] = element; }} role="option" aria-selected={highlightedResult === onRack.length + index}
                tabIndex={-1} className="billing__result" onMouseEnter={() => setHighlightedResult(onRack.length + index)}
                onMouseDown={(event) => event.preventDefault()} onClick={() => void chooseMedicine(medicine)}>
                <span><b>{medicine.brand}</b><small>{substitute.molecule} {fmtStrength(medicine.strength)}</small></span>
                <span className="billing__resultmeta"><b>{money(medicine.bestBatch?.mrp ?? 0)}{medicine.packSize > 1 ? "/strip" : ""}</b></span>
              </button>)}
            </section>}
            {offRack.length > 0 && <section className="billing__resultgroup billing__resultgroup--off">
              <h4>Not on your rack</h4>
              {offRack.map((medicine) => <div key={medicine.productId} className="billing__result billing__result--off">
                <span><b>{medicine.brand}</b><small>{medicine.molecule} {fmtStrength(medicine.strength)}</small></span>
                <button onClick={() => addToBuyList(medicine)}>Add to buy list</button>
              </div>)}
            </section>}
            {noResults && <div className="billing__noresult">No medicine matches &ldquo;{query}&rdquo;.</div>}
            {buyList.length > 0 && <div className="billing__buylist"><span>Buy list</span>{buyList.map((item) => <button key={item.productId} title="Remove from buy list" onClick={() => setBuyList((current) => current.filter((candidate) => candidate.productId !== item.productId))}>{item.brand} ×</button>)}</div>}
          </div>
        )}

        {picked && isScheduled(picked.schedule) && <div className="billing__capture">
          <b>H1 register · {picked.brand}</b>
          <input placeholder="patient" value={patient} onChange={(event) => setPatient(event.target.value)} />
          <input placeholder="prescriber" value={prescriber} onChange={(event) => setPrescriber(event.target.value)} />
          <button disabled={!patient || !prescriber} onClick={() => addMedicine(picked, patient, prescriber, pickedRequest ?? {})}>Add to register and bill</button>
        </div>}

        {pendingBatch && <BatchPicker
          medId={pendingBatch.medicine.productId}
          title={pendingBatch.medicine.brand}
          batches={pendingBatch.batches}
          pack={pendingBatch.medicine.packSize}
          onCancel={() => { setPendingBatch(null); setMessage(""); searchInput.current?.focus(); }}
          onPick={(batch) => { void addMedicine(pendingBatch.medicine, pendingBatch.patient, pendingBatch.prescriber, { ...pendingBatch.options, batchId: batch.batchId }); }} />}

        {shortfall && (() => {
          const { medicine, candidate } = shortfall;
          const plan = candidate.plan;
          const shortBatch = candidate.batches.find((batch) => batch.batchId === plan.shortBatchId);
          if (!shortBatch) return null;
          const pack = medicine.packSize;
          const asked = plan.lines.filter((line) => line.batchId === shortBatch.batchId).reduce((sum, line) => sum + line.base, 0);
          const preferStrips = plan.lines.every((line) => line.unit === "strip");
          // every line of the request, with the short batch cut back to what it holds; `extra` is where the rest comes from
          const build = (extra?: HeldBatch) => {
            const parts = new Map<string, number>();
            for (const line of plan.lines) {
              const base = line.batchId === shortBatch.batchId ? 0 : line.base;
              parts.set(line.batchId as string, (parts.get(line.batchId as string) ?? 0) + base);
            }
            parts.set(shortBatch.batchId, shortBatch.qty);
            if (extra) parts.set(extra.batchId, (parts.get(extra.batchId) ?? 0) + plan.shortBase);
            return [...parts.entries()].filter(([, base]) => base > 0)
              .map(([batchId, base]) => ({ batchId, ...lineFromBase(base, pack, preferStrips) }));
          };
          return <ShortfallPrompt
            brand={medicine.brand} pack={pack}
            short={{ batchNo: shortBatch.batchNo, heldBase: shortBatch.qty, askedBase: asked }}
            others={candidate.batches.filter((batch) => batch.batchId !== shortBatch.batchId && !plan.lines.some((line) => line.batchId === batch.batchId))}
            onCancel={() => { setShortfall(null); setMessage(""); searchInput.current?.focus(); }}
            onSplit={(batch) => { void addLinesTogether(medicine, build(batch)); }}
            onSellHeld={() => { void addLinesTogether(medicine, build()); }}
            onSellAnyway={() => {
              void addLinesTogether(medicine, plan.lines.map((line) => ({ batchId: line.batchId as string, qty: line.qty, unit: line.unit })),
                " · record was short: count this shelf");
            }} />;
        })()}
      </div>

      <section className="billing__gridwrap">
        <header className="billing__gridhead"><h3>Counter {activeSlot ?? "—"}{sale?.label ? ` · ${sale.label}` : ""}</h3><output className="billing__status" title={message}>{message}</output><span>{sale?.lines.length ?? 0} line{sale?.lines.length === 1 ? "" : "s"}</span></header>
        <div className="billing__gridscroll" ref={billScroll} onKeyDown={(event) => {
          if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey
              || !["ArrowDown", "ArrowUp", "Delete"].includes(event.key) || !sale?.lines.length) return;
          const target = event.target as HTMLElement;
          if (["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName) || target.isContentEditable) return;
          const currentId = target.closest("tr[data-line-id]")?.getAttribute("data-line-id") ?? selectedLine?.lineId;
          if (event.key === "Delete") {
            event.preventDefault(); event.stopPropagation();
            if (!event.repeat) void removeLine(sale.lines.find((line) => line.lineId === currentId) ?? null);
            return;
          }
          const currentIndex = sale.lines.findIndex((line) => line.lineId === currentId);
          const direction = event.key === "ArrowDown" ? 1 : -1;
          const nextIndex = Math.max(0, Math.min(sale.lines.length - 1, currentIndex + direction));
          event.preventDefault();
          focusBillLine(sale.lines[nextIndex].lineId);
        }}>
          <table className="billing__grid" aria-label="Medicines on this bill">
            <thead><tr><th>#</th><th>Product</th><th>Batch</th><th>Exp</th><th>Pack</th><th className="ta-right">Rate</th><th className="ta-right">MRP</th><th className="ta-center">Qty</th><th className="ta-right">Disc</th><th className="ta-right">Amount</th></tr></thead>
            <tbody>
              {(sale?.lines ?? []).map((line, index) => {
                const batch = batches[line.lineId];
                const discount = discountEntry(line, sale);
                return <tr key={line.lineId} ref={(element) => { billRows.current[line.lineId] = element; }} data-line-id={line.lineId}
                  tabIndex={line.lineId === selectedLine?.lineId ? 0 : -1} aria-selected={line.lineId === selectedLine?.lineId}
                  className={line.lineId === selectedLine?.lineId ? "is-selected" : ""}
                  onFocus={() => setSelectedLineId(line.lineId)} onClick={(event) => {
                    setSelectedLineId(line.lineId);
                    if (!(event.target as HTMLElement).closest("input, select, textarea, button, [contenteditable]")) focusBillLine(line.lineId);
                  }}>
                  <td className="ta-center">{index + 1}</td>
                  <td className="billing__productcell"><span>{line.medName}{line.scheduled && <small>H1</small>}</span><button title={line.scheduled ? "Scheduled lines remain tied to their register entry" : "Remove line"} aria-label={`Remove ${line.medName}`} disabled={line.scheduled} onClick={(event) => { event.stopPropagation(); void removeLine(line); }}>×</button></td>
                  <td className="mono">{batch?.batchNo ?? line.batchId ?? "—"}</td>
                  <td>{fmtExp(batch?.exp)}</td>
                  <td>{line.packSize > 1
                    ? <>strip / {line.packSize}{line.saleUnit === "strip" && <small className="billing__tabsnote" title={`${line.displayQty} strips of ${line.packSize} tablets`}> = {line.qty} tabs</small>}</>
                    : "unit"}</td>
                  <td className="ta-right">{batch?.purchaseRate ? money(batch.purchaseRate) : "—"}</td>
                  <td className="ta-right">{money(line.mrp)}</td>
                  <td className="ta-center"><div className="billing__qtyentry" onClick={(event) => event.stopPropagation()}>
                    <input
                      key={`${line.lineId}-${line.displayQty}-${line.saleUnit}`}
                      ref={(element) => { lineQuantityInputs.current[line.lineId] = element; }}
                      className="billing__qtyinput"
                      aria-label={`Quantity for ${line.medName}`}
                      type="number"
                      min={1}
                      defaultValue={line.displayQty}
                      disabled={line.scheduled}
                      onFocus={(event) => event.currentTarget.select()}
                      onBlur={(event) => void commitLineQuantity(line, event.currentTarget.value)}
                      onKeyDown={(event) => { if (event.key === "Enter") event.currentTarget.blur(); }}
                    />
                    {line.packSize > 1 && !line.scheduled
                      ? <button className="billing__unittoggle" title={`Change to ${line.saleUnit === "strip" ? "Tab" : "Strip"}`} onMouseDown={(event) => event.preventDefault()} onClick={() => void toggleLineUnit(line)}>{line.saleUnit === "strip" ? "Strip" : "Tab"}</button>
                      : <span className="billing__unitlabel">{unitLabel(selectedProduct, line)}</span>}
                  </div></td>
                  <td className="ta-right"><div className={`billing__line-discount${discount.inherited ? "" : " is-override"}`}
                    title={discount.inherited ? "Discount for this medicine" : "Separate medicine discount. Clear to use the bill discount."}>
                    <CounterDiscountInput value={discount.value} unit={discount.unit} label={`Discount for ${line.medName}`}
                      className="billing__lineDiscount" onCommit={(raw) => commitLineDiscount(line, raw)}
                      onPendingChange={(pending) => updateDiscountPending(line.lineId, pending)} />
                    <span aria-hidden="true">{discount.unit}</span>
                  </div></td>
                  <td className="ta-right billing__amount">{money(line.lineTotal)}</td>
                </tr>;
              })}
              {(!sale || sale.lines.length === 0) && <tr className="billing__emptyrow"><td className="ta-center">1</td><td colSpan={9}>Find a medicine above and add it to this bill.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <div className="billing__details" data-panel={detailPanel}>
        <div className="billing__paneltabs" role="tablist" aria-label="Counter details">
          {(["totals", "product", "camera"] as const).map((panel, index, panels) => (
            <button key={panel} role="tab" aria-selected={detailPanel === panel} tabIndex={detailPanel === panel ? 0 : -1}
              onClick={() => setDetailPanel(panel)} onKeyDown={(event) => {
                const next = event.key === "ArrowRight" ? (index + 1) % panels.length
                  : event.key === "ArrowLeft" ? (index + panels.length - 1) % panels.length
                  : event.key === "Home" ? 0 : event.key === "End" ? panels.length - 1 : null;
                if (next === null) return;
                event.preventDefault();
                setDetailPanel(panels[next]);
                (event.currentTarget.parentElement?.children[next] as HTMLButtonElement)?.focus();
              }}>{panel === "totals" ? "Totals" : panel === "product" ? "Product" : scanPending ? "Camera - review" : "Camera"}</button>
          ))}
        </div>
        <div className={`billing__panels billing__panels--cam${scanPending ? " billing__panels--pending" : ""}`}>
        <StripCamera key={activeId ?? "none"} contextId={activeId ?? "none"} onIdentified={putScannedBatchOnBill} onPendingChange={updateScanPending}
          incoming={phoneStrips} onIncomingHandled={phoneStripHandled} badge={<PhoneScannerBadge connected={phoneConnected} />} />

        <section className="billing__panel billing__productpanel">
          <header>Medicine <span>{selectedLine ? `${selectedLine.medName} · ${productMeta}` : "None"}</span></header>
          <div className="billing__productgrid">
            <div><small>Total stock</small><b>{totalStock === undefined ? "—" : `${totalStock} ${selectedLine && selectedLine.packSize > 1 ? "tab" : "unit"}`}</b></div>
            <div><small>Shelf</small><b>{shelf(selectedBatch?.locationId)}</b></div>
            <div title={`Buy price for 1 full ${purchaseUnit}, before GST.`}><small>Buy price</small><b>{purchaseKnown && selectedBatch ? money(selectedBatch.purchaseRate) : "—"}</b></div>
            <div><small>Pack</small><b>{selectedLine ? selectedLine.packSize > 1 ? `${selectedLine.packSize} tabs` : selectedProduct?.form || "unit" : "—"}</b></div>
            <div><small>Schedule</small><b>{selectedProduct?.schedule?.toUpperCase() || "—"}</b></div>
            <div className="billing__purchase-cost" title={costTitle}><small>Cost with GST</small>
              <b>{selectedBatch?.effectivePurchaseCost != null ? money(selectedBatch.effectivePurchaseCost) : "—"}</b>
            </div>
          </div>
        </section>

        <section className="billing__panel billing__totals">
          <header>Bill total</header>
          <div className="billing__totalbody">
            <div><span>MRP total</span><b>{money(sale?.gross ?? 0)}</b></div>
            <div className="billing__billdisc">
              <label htmlFor="bill-discount" title="Does not add another discount to medicines with a separate discount.">Discount</label>
              <div>
                <span className="billing__discountseg" role="group" aria-label="Discount type">
                  <button className={discountMode === "amount" ? "is-active" : ""} disabled={discountPending} aria-label="Discount in rupees" aria-pressed={discountMode === "amount"} title="Discount in rupees" onClick={() => changeDiscountMode("amount")}>₹</button>
                  <button className={discountMode === "percent" ? "is-active" : ""} disabled={discountPending} aria-label="Discount in percent" aria-pressed={discountMode === "percent"} title="Discount in percent" onClick={() => changeDiscountMode("percent")}>%</button>
                </span>
                <CounterDiscountInput id="bill-discount" inputRef={discountInput} value={Number(discountDraft) || 0}
                  unit={discountMode === "percent" ? "%" : "₹"} label="Bill discount"
                  onCommit={(raw) => commitBillDiscount(discountMode, raw)} onPendingChange={(pending) => updateDiscountPending("bill", pending)} />
                <b aria-label="Total discount" title="Total discount on this bill">−{money(sale?.discountTotal ?? ((sale?.itemDiscount ?? 0) + (sale?.billDiscount ?? 0)))}</b>
              </div>
            </div>
            <div className="billing__adjustment">
              <label htmlFor="bill-adjustment">Adjust amount</label>
              <div className="billing__adjustment-entry">
                <span aria-hidden="true">−₹</span>
                <CounterDiscountInput key={`adjustment-${activeId ?? "none"}`} id="bill-adjustment"
                  value={(sale?.adjustment ?? 0) / 100} unit="₹" label="Adjust amount"
                  onCommit={commitAdjustment} onPendingChange={(pending) => updateDiscountPending("adjustment", pending)} />
              </div>
            </div>
            <div className="billing__net" aria-live="polite" aria-busy={discountPending || undefined}><span>To pay</span><b>{money(sale?.total ?? 0)}</b></div>
          </div>
          <div className="billing__settle" aria-label="Payment type"><button className={paymentChoice === "paid" ? "is-selected" : ""} aria-pressed={paymentChoice === "paid"} onClick={() => selectPayment("paid")}>Paid</button><button className={paymentChoice === "udhar" ? "is-selected" : ""} aria-pressed={paymentChoice === "udhar"} onClick={() => selectPayment("udhar")}>Udhaar</button></div>
        </section>
        </div>
      </div>

      {bill && !savedBillId && <div className="billing__receipt" role="status"><b>{bill.billNo} · {money(bill.total)}</b><span>Saved</span><button onClick={() => { setPrintMode(undefined); setSavedBillId(bill.saleId); }}>View / print</button><button aria-label="Dismiss saved bill" onClick={() => setBill(null)}>×</button></div>}
      {savedBillId && <BillPrintDialog saleId={savedBillId} initialMode={printMode} onClose={() => setSavedBillId(null)} />}
      {detailsOpen && activeId && <div className="billing__customer-overlay" onClick={event => { if (event.target === event.currentTarget) setDetailsOpen(false); }}>
        <section role="dialog" aria-modal="true" aria-label="Customer bill details" onKeyDown={event => { if (event.key === "Escape") { event.stopPropagation(); setDetailsOpen(false); } }}>
          <header><h3>Customer details</h3><button title="Close details" aria-label="Close details" onClick={() => setDetailsOpen(false)}><X size={18} /></button></header>
          <label>Customer name<input autoFocus value={labelDraft} onChange={event => setLabelDraft(event.target.value)} /></label>
          <label>Address<textarea rows={2} value={receiptDetails[activeId]?.address || ""} onChange={event => setReceiptDetails(current => ({ ...current, [activeId]: { doctor: current[activeId]?.doctor || "", address: event.target.value } }))} /></label>
          <label>Doctor<input value={receiptDetails[activeId]?.doctor || ""} onChange={event => setReceiptDetails(current => ({ ...current, [activeId]: { address: current[activeId]?.address || "", doctor: event.target.value } }))} /></label>
          <button className="btn btn--primary" onClick={() => { setDetailsOpen(false); void commitLabel(); }}>Done</button>
        </section>
      </div>}
    </div>
  );
}