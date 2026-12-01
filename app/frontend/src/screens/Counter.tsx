import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Save, X } from "lucide-react";
import { BillPrintDialog } from "../components/BillPrintDialog";
import { BatchPicker } from "../components/BatchPicker";
import { ShortfallPrompt } from "../components/ShortfallPrompt";
import { RequestLine } from "../components/RequestLine";
import { NO_RX, PrescriptionPanel, type RxChoice } from "../components/PrescriptionPanel";
import { lineFromBase, type SaleUnit } from "../units";
import { newCorrelation, reportStation, runQuery, sendCommand, type Rejection } from "../ipc";
import type { PaperMode, ShopSettings } from "../printing";
import type {
  AvailabilityView,
  BatchRef,
  CounterRow,
  CreditReviewItem,
  CustomerSearchHit,
  DoctorView,
  FamilyDetailsView,
  FamilyMemberBalance,
  HeldBatch,
  MedView,
  ProductView,
  PurchaseRecallHit,
  ResolveResult,
  SaleLineView,
  SaleView,
  SpokenCandidate,
} from "../types";

const SHOWN_SLOTS = 5;     // counters offered by default; an open bill beyond these stays visible
const EXPIRY_WARN_MONTHS = 3;
const BUYLIST_KEY = "rx.buylist.v1";

type AddOptions = { batchId?: string; qty?: number; unit?: SaleUnit; prescriptionId?: string };
type PendingBatch = { medicine: MedView; batches: HeldBatch[]; patient?: string; prescriber?: string; options: AddOptions; lineId?: string };
type Shortfall = { medicine: MedView; candidate: SpokenCandidate };
const money = (paise: number) => "₹" + (Math.abs(paise) / 100).toFixed(2);
const isScheduled = (schedule: string) => (schedule || "").toLowerCase() === "h1";
const fmtStrength = (strength: string) => (strength || "").replace(/(\d)\s*([a-zA-Z%]+)/, "$1 $2");
const MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function fmtExp(iso?: string | null): string {
  if (!iso) return "—";
  const [year, month] = iso.split("-");
  return `${MONTHS[Number(month)] || month} ${year}`;
}

// A lot that is already out of date, or will be within three months, is flagged on the bill.
function expiresSoon(iso?: string | null, now = new Date()): boolean {
  if (!iso) return false;
  const limit = new Date(now.getFullYear(), now.getMonth() + EXPIRY_WARN_MONTHS, now.getDate());
  const pad = (value: number) => String(value).padStart(2, "0");
  return iso.slice(0, 10) < `${limit.getFullYear()}-${pad(limit.getMonth() + 1)}-${pad(limit.getDate())}`;
}

function shelf(location?: string | null): string {
  return (location || "").replace(/^shelf[-\s]?/i, "").toUpperCase() || "—";
}

function describe(error: unknown): string {
  if (error && typeof error === "object" && "code" in error) {
    const rejection = error as Rejection;
    return `${rejection.code}${rejection.message ? " — " + rejection.message : ""}`;
  }
  if (error instanceof TypeError && /fetch|network/i.test(error.message)) {
    return "Backend not reachable — please wait or retry.";
  }
  return error instanceof Error ? error.message : String(error);
}

type BoardSlot = { slot: number; sale: CounterRow | null };
type BuyItem = { productId: string; brand: string; molecule: string; strength: string };

function buildBoard(rows: CounterRow[]): BoardSlot[] {
  const bySlot = new Map<number, CounterRow>();
  const leftovers: CounterRow[] = [];
  for (const row of rows) {
    if (row.counter && row.counter >= 1 && !bySlot.has(row.counter)) bySlot.set(row.counter, row);
    else leftovers.push(row);
  }
  let next = 1;
  for (const row of leftovers) {
    while (bySlot.has(next)) next += 1;
    bySlot.set(next, row);
  }
  const slots: BoardSlot[] = Array.from({ length: SHOWN_SLOTS }, (_, index) => ({
    slot: index + 1,
    sale: bySlot.get(index + 1) ?? null,
  }));
  const extraSlots = [...bySlot.keys()]
    .filter((slot) => slot > SHOWN_SLOTS)
    .sort((a, b) => a - b);
  for (const slot of extraSlots) {
    const row = bySlot.get(slot)!;
    if (row.status === "open" || row.itemCount > 0) {
      slots.push({ slot, sale: row });
    }
  }
  return slots;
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
  const [medBatches, setMedBatches] = useState<Record<string, HeldBatch[]>>({});
  const [selectedLineId, setSelectedLineId] = useState<string | null>(null);
  const [selectedProduct, setSelectedProduct] = useState<ProductView | null>(null);
  const [distributors, setDistributors] = useState<Record<string, string>>({});
  const [labelDraft, setLabelDraft] = useState("");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<ResolveResult | null>(null);
  const [resultsOpen, setResultsOpen] = useState(false);
  const [highlightedResult, setHighlightedResult] = useState(-1);
  const [picked, setPicked] = useState<MedView | null>(null);
  const [pendingBatch, setPendingBatch] = useState<PendingBatch | null>(null);
  const [shortfall, setShortfall] = useState<Shortfall | null>(null);
  const [availability, setAvailability] = useState<AvailabilityView | null>(null);
  const [pickedRequest, setPickedRequest] = useState<AddOptions | null>(null);
  const [patient, setPatient] = useState("");
  const [rxChoice, setRxChoice] = useState<RxChoice>(NO_RX);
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
  const [custQuery, setCustQuery] = useState("");
  const [custHits, setCustHits] = useState<CustomerSearchHit[]>([]);
  const [linkedCustomer, setLinkedCustomer] = useState<CustomerSearchHit | null>(null);
  const [buyerName, setBuyerName] = useState("");
  const [newBuyerFullName, setNewBuyerFullName] = useState("");
  const [newBuyerRelation, setNewBuyerRelation] = useState("Son");
  const [rememberBuyer, setRememberBuyer] = useState(true);
  const [patientName, setPatientName] = useState("");
  const [recallOpen, setRecallOpen] = useState(false);
  const [recallMode, setRecallMode] = useState<"details" | "existing" | "new">("existing");
  const [recallQuery, setRecallQuery] = useState("");
  const [recallHits, setRecallHits] = useState<PurchaseRecallHit[]>([]);
  const [recallHistoryLoaded, setRecallHistoryLoaded] = useState(false);
  const [doctors, setDoctors] = useState<DoctorView[]>([]);
  const [newCustForm, setNewCustForm] = useState({ name: "", phone: "", buildingName: "", doctorName: "" });
  const [doctorDraft, setDoctorDraft] = useState("");
  const [familyModalOpen, setFamilyModalOpen] = useState(false);
  const [familyDetails, setFamilyDetails] = useState<FamilyDetailsView | null>(null);
  const [selectedFamilyMember, setSelectedFamilyMember] = useState<FamilyMemberBalance | null>(null);
  const [memberMeds, setMemberMeds] = useState<PurchaseRecallHit[]>([]);
  const [memberMedsLoading, setMemberMedsLoading] = useState(false);
  const [shortfallRequest, setShortfallRequest] = useState<{
    medId: string;
    medName: string;
    packSize: number;
    unit: "strip" | "tab" | "unit";
    desiredDisplay: number;
    soldDisplay: number;
    soldUnit: "strip" | "tab" | "unit";
    shortfallDisplay: number;
    shortfallBase: number;
    customerName: string;
  } | null>(null);
  const [savingShortfallReq, setSavingShortfallReq] = useState(false);
  const [quickReqOpen, setQuickReqOpen] = useState(false);
  const [reqCustQuery, setReqCustQuery] = useState("");
  const [reqCustHits, setReqCustHits] = useState<CustomerSearchHit[]>([]);
  const [reqCustId, setReqCustId] = useState<string>("");
  const [reqCustName, setReqCustName] = useState("");
  const [reqPastMeds, setReqPastMeds] = useState<PurchaseRecallHit[]>([]);
  const [quickReqMed, setQuickReqMed] = useState("");
  const [reqMedMatches, setReqMedMatches] = useState<MedView[]>([]);
  const [reqItems, setReqItems] = useState<{
    medId: string;
    medName: string;
    qty: number;
    packSize: number;
    unit: "strip" | "tab" | "unit";
    mrp: number;
  }[]>([]);
  const [reqUpfrontPaid, setReqUpfrontPaid] = useState(false);
  const [reqPaidRupees, setReqPaidRupees] = useState("");
  const [pendingApproval, setPendingApproval] = useState<{ reviewId: string; customerName: string; amount: number; status: string } | null>(null);
  const [discountPending, setDiscountPending] = useState(false);
  const pendingDiscounts = useRef(new Set<string>());
  const updateDiscountPending = useCallback((field: string, pending: boolean) => {
    if (pending) pendingDiscounts.current.add(field);
    else pendingDiscounts.current.delete(field);
    setDiscountPending(pendingDiscounts.current.size > 0);
  }, []);
  const [detailPanel, setDetailPanel] = useState<"totals" | "product">("totals");
  const [buyList, setBuyList] = useState<BuyItem[]>(() => {
    try { return JSON.parse(localStorage.getItem(BUYLIST_KEY) || "[]"); }
    catch { return []; }
  });
  const debounce = useRef<number | undefined>(undefined);
  useEffect(() => {
    const tell = () => { void reportStation(activeId ? "counter" : "idle", activeId ?? "", "Counter"); };
    tell();
    const heartbeat = window.setInterval(tell, 30000);
    return () => window.clearInterval(heartbeat);
  }, [activeId]);
  useEffect(() => () => { void reportStation("idle"); }, []);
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

  useEffect(() => {
    setPendingBatch(null);
    setShortfall(null);
    setShortfallRequest(null);
    setPickedRequest(null);
    setPendingApproval(null);
    setCustHits([]);
    setCustQuery("");
    setFamilyModalOpen(false);
    setSelectedFamilyMember(null);
    setMemberMeds([]);
  }, [activeId]);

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

    if (next?.customerId) {
      try {
        const custRes = await runQuery<CustomerSearchHit[]>({ name: "customer.searchWithHousehold", params: { q: next.label || next.customerId } });
        const exact = (custRes.data ?? []).find((c) => c.customerId === next.customerId) ?? null;
        setLinkedCustomer(exact);
        if (exact) {
          setBuyerName((prev) => prev || next.buyerName || exact.name);
          setPatientName((prev) => prev || next.patientName || exact.name);
        }
      } catch {
        setLinkedCustomer(null);
      }
    } else {
      setLinkedCustomer(null);
    }

    const uniqueMeds = [...new Set((next?.lines ?? []).map((line) => line.medId))];
    const [pairs, heldPairs] = await Promise.all([
      Promise.all((next?.lines ?? []).map(async (line): Promise<[string, BatchRef | null]> => {
        if (!line.batchId) return [line.lineId, null];
        try {
          const batch = await runQuery<BatchRef | null>({ name: "inventory.getBatch", params: { id: line.batchId } });
          return [line.lineId, batch.data];
        } catch {
          return [line.lineId, null];
        }
      })),
      Promise.all(uniqueMeds.map(async (medId): Promise<[string, HeldBatch[]]> => {
        try {
          const held = await runQuery<HeldBatch[]>({ name: "inventory.getProductBatches", params: { medId, merge: true } });
          return [medId, Array.isArray(held.data) ? held.data : []];
        } catch {
          return [medId, []];
        }
      })),
    ]);
    setBatches(Object.fromEntries(pairs));
    setMedBatches((current) => ({ ...current, ...Object.fromEntries(heldPairs) }));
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
    const empty = sale ? sale.lines.length === 0 : (!current || current.itemCount === 0);
    await sendCommand({
      name: empty ? "sale.void" : "sale.park",
      payload: empty ? { saleId: activeId, reason: "empty counter" } : { saleId: activeId },
      correlation: newCorrelation(),
    });
  }, [activeId, board, sale]);

  const openNextFree = useCallback(async (rows: CounterRow[]) => {
    const used = new Set(buildBoard(rows).filter((slot) => slot.sale).map((slot) => slot.slot));
    let free = 1;
    while (free <= SHOWN_SLOTS && used.has(free)) free += 1;
    if (free > SHOWN_SLOTS) {
      const fallback = rows.find((row) => row.status === "open") ?? rows[0] ?? null;
      if (fallback) {
        if (fallback.status !== "open") {
          await sendCommand({ name: "sale.resume", payload: { saleId: fallback.saleId }, correlation: newCorrelation() });
        }
        await showSale(fallback.saleId);
        await loadBoard();
        return;
      }
      setActiveId(null);
      setSale(null);
      return;
    }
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
    await stashActive();
    const response = await sendCommand({
      name: "sale.start",
      payload: { counter: slot, label: null },
      correlation: newCorrelation(),
    });
    await showSale(String(response.result.saleId));
    await loadBoard();
  }, [loadBoard, showSale, stashActive]);

  const addCounter = useCallback(async () => {
    if (savingBillRef.current) return;
    if (pendingDiscounts.current.size) { setMessage("Wait for the bill amount to update."); return; }
    const activeBoardSlot = board.find((slot) => slot.sale?.saleId === activeId) ?? null;
    const activeEmpty = sale ? sale.lines.length === 0 : (activeBoardSlot?.sale?.itemCount ?? 0) === 0;
    if (activeBoardSlot && activeBoardSlot.slot > SHOWN_SLOTS && activeEmpty) {
      searchInput.current?.focus();
      return;
    }
    const occupied = new Set(
      board
        .filter((slot) => slot.sale && slot.sale.saleId !== activeId)
        .map((slot) => slot.slot),
    );
    if (activeBoardSlot?.sale && !activeEmpty) occupied.add(activeBoardSlot.slot);
    let nextSlot = SHOWN_SLOTS + 1;
    while (occupied.has(nextSlot)) nextSlot += 1;
    await openCounter(nextSlot);
  }, [activeId, board, openCounter, sale]);

  const switchTo = useCallback(async (row: CounterRow) => {
    if (savingBillRef.current) return;
    if (row.saleId === activeId) return;
    if (pendingDiscounts.current.size) { setMessage("Wait for the bill amount to update."); return; }
    try {
      await stashActive();
      await sendCommand({ name: "sale.resume", payload: { saleId: row.saleId }, correlation: newCorrelation() });
      await showSale(row.saleId);
      await loadBoard();
    } catch (error) {
      setMessage(describe(error));
    }
  }, [activeId, loadBoard, showSale, stashActive]);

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
  const selectedBatchId = selectedBatch?.batchId;

  useEffect(() => {
    let cancelled = false;
    setSelectedProduct(null);
    if (!selectedLine?.medId) return;
    runQuery<ProductView | null>({ name: "inventory.getProduct", params: { id: selectedLine.medId } })
      .then((product) => { if (!cancelled) setSelectedProduct(product.data); })
      .catch(() => { if (!cancelled) setMessage("Could not load the selected product's details."); });
    return () => { cancelled = true; };
  }, [selectedLine?.medId, activeId]);

  useEffect(() => {
    if (!selectedBatchId || selectedBatchId in distributors) return;
    let cancelled = false;
    runQuery<{ origin: { distributor: string } | null } | null>({ name: "search.provenance", params: { batch: selectedBatchId } })
      .then((response) => { if (!cancelled) setDistributors((current) => ({ ...current, [selectedBatchId]: response.data?.origin?.distributor ?? "" })); })
      .catch(() => { if (!cancelled) setDistributors((current) => ({ ...current, [selectedBatchId]: "" })); });
    return () => { cancelled = true; };
  }, [selectedBatchId, distributors]);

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
      const trimmed = value.trim();
      if (!trimmed) { setResults(null); resultsOpenIntent.current = false; setResultsOpen(false); return; }
      try {
        const response = await runQuery<ResolveResult>({ name: "search.resolve", params: { q: value } });
        if (sequence === searchSequence.current) {
          setResults(response.data);
          setMessage((cur) => cur.startsWith("Backend not reachable") ? "" : cur);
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

  /** An H1 line: patient and prescriber go to the register as before. If the pharmacist chose an earlier prescription the
   *  line is dispensed against it; if they chose to record a new one, it is recorded first. Neither is required. */
  async function addScheduled() {
    if (!picked) return;
    let prescriptionId = rxChoice.prescriptionId ?? undefined;
    if (!prescriptionId && rxChoice.draft) {
      const id = `rx-${newCorrelation()}`;
      try {
        await sendCommand({ name: "prescription.record", correlation: `rec-${id}`, payload: {
          prescriptionId: id, patient: patient.trim(), prescriber: prescriber.trim(), issuedOn: rxChoice.draft.issuedOn,
          items: [{ medId: picked.productId, qty: rxChoice.draft.qty, unit: rxChoice.draft.unit }] } });
      } catch (error) { setMessage("rejected: " + describe(error)); return; }
      prescriptionId = id;
    }
    setRxChoice(NO_RX);
    await addMedicine(picked, patient, prescriber, { ...(pickedRequest ?? {}), prescriptionId });
  }

  async function addMedicine(medicine: MedView, enteredPatient?: string, enteredPrescriber?: string, options: AddOptions = {}) {
    if (!activeId) return;
    if (isScheduled(medicine.schedule) && (!enteredPatient || !enteredPrescriber)) {
      setPicked(medicine);
      setMessage("patient and prescriber are required for this scheduled medicine");
      return;
    }
    try {
      // Auto-select the first saleable batch (FEFO); if multiple batches exist on the shelf
      // (including any provisional/unverified lot), the added row offers an inline batch dropdown.
      let batchId = options.batchId;
      if (!batchId) {
        const held = (await runQuery<HeldBatch[]>({ name: "inventory.getProductBatches", params: { medId: medicine.productId, merge: true } })).data;
        if (!Array.isArray(held) || held.length === 0) { setMessage(`${medicine.brand} has no saleable batch`); return; }
        setMedBatches((current) => ({ ...current, [medicine.productId]: held }));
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
          prescriptionId: options.prescriptionId,
        },
        correlation: newCorrelation(),
      });
      const lineId = String(response.result.lineId);
      setMessage("");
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
      setMessage(note ? note.replace(/^\s*·\s*/, "") : "");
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
        setMessage(`${candidate.brand}: pack size not recorded, assuming ${candidate.packSize} tabs per strip`);
      }
      return;
    }
    if (plan.state === "short") { setShortfall({ medicine, candidate }); setMessage(`${candidate.brand}: not enough in that batch`); return; }
    if (plan.lines.length > 1) { setMessage("Say the batch for each quantity"); return; }
    const first = plan.lines[0];
    if (plan.state === "unknown") setMessage(`Batch ${first.batchHeard} is not on the shelf for ${candidate.brand} - choose one`);
    await addMedicine(medicine, undefined, undefined, { qty: first.qty, unit: first.unit });
  }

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

  async function applyDesiredQuantity(line: SaleLineView, next: number, unit: "strip" | "tab" | "unit") {
    if (!activeId) return;
    const pack = Math.max(line.packSize || 1, 1);
    const desiredBase = unit === "strip" ? next * pack : next;

    const heldRes = await runQuery<HeldBatch[]>({ name: "inventory.getProductBatches", params: { medId: line.medId, merge: true } }).catch(() => null);
    const held = Array.isArray(heldRes?.data) && heldRes.data.length > 0
      ? heldRes.data
      : (medBatches[line.medId] ?? []);
    if (Array.isArray(heldRes?.data) && heldRes.data.length > 0) {
      setMedBatches((current) => ({ ...current, [line.medId]: heldRes.data }));
    }

    const lineBatch = batches[line.lineId];
    if (held.length === 0 && !lineBatch) {
      await setLineQuantity(line, next, unit);
      return;
    }

    const otherLines = (sale?.lines ?? []).filter((other) => other.lineId !== line.lineId);
    const otherOnMed = otherLines.filter((other) => other.medId === line.medId).reduce((sum, other) => sum + other.qty, 0);
    const otherOnBatch = line.batchId
      ? otherLines.filter((other) => other.batchId === line.batchId).reduce((sum, other) => sum + other.qty, 0)
      : 0;

    const totalAvailBase = held.length > 0
      ? Math.max(0, held.reduce((sum, b) => sum + Math.max(0, b.qty), 0) - otherOnMed)
      : Math.max(0, (lineBatch?.qty ?? 0) - otherOnBatch);

    const currentBatchAvailBase = held.length > 0
      ? Math.max(0, (held.find((b) => b.batchId === line.batchId)?.qty ?? lineBatch?.qty ?? 0) - otherOnBatch)
      : Math.max(0, (lineBatch?.qty ?? 0) - otherOnBatch);

    if (desiredBase <= currentBatchAvailBase) {
      await setLineQuantity(line, next, unit);
      return;
    }

    // Desired quantity exceeds current batch, or exceeds total stock across all batches.
    const capBase = Math.min(desiredBase, totalAvailBase);
    let soldUnit: "strip" | "tab" | "unit" = unit;
    let soldDisplay = next;
    let soldBase = capBase;

    if (desiredBase > totalAvailBase) {
      if (unit === "strip" && pack > 1) {
        const wholeStrips = Math.floor(totalAvailBase / pack);
        if (wholeStrips >= 1) {
          soldDisplay = wholeStrips;
          soldUnit = "strip";
          soldBase = wholeStrips * pack;
        } else if (totalAvailBase > 0) {
          soldDisplay = totalAvailBase;
          soldUnit = "tab";
          soldBase = totalAvailBase;
        } else {
          soldDisplay = 0;
          soldUnit = "strip";
          soldBase = 0;
        }
      } else {
        soldDisplay = totalAvailBase;
        soldUnit = unit;
        soldBase = totalAvailBase;
      }
    }

    if (soldBase > 0) {
      if (soldBase > currentBatchAvailBase && held.length > 1) {
        // Allocate across available batches starting with the line's batch.
        const orderedBatches = [
          ...(held.filter((b) => b.batchId === line.batchId)),
          ...(held.filter((b) => b.batchId !== line.batchId)),
        ];
        const usedByOther = new Map<string, number>();
        for (const other of otherLines) {
          if (other.batchId) usedByOther.set(other.batchId, (usedByOther.get(other.batchId) ?? 0) + other.qty);
        }
        let rem = soldBase;
        const allocations: { batchId: string; qty: number; unit: "strip" | "tab" | "unit" }[] = [];
        for (const b of orderedBatches) {
          if (rem <= 0) break;
          const bAvail = Math.max(0, b.qty - (usedByOther.get(b.batchId) ?? 0));
          const take = Math.min(rem, bAvail);
          if (take <= 0) continue;
          const chunk = lineFromBase(take, pack, soldUnit === "strip");
          allocations.push({ batchId: b.batchId, qty: chunk.qty, unit: chunk.unit });
          rem -= take;
        }
        if (allocations.length > 0) {
          await sendCommand({
            name: "sale.setLineQuantity",
            payload: { saleId: activeId, lineId: line.lineId, qty: allocations[0].qty, unit: allocations[0].unit },
            correlation: newCorrelation(),
          });
          if (allocations.length > 1) {
            await sendCommand({
              name: "sale.addLines",
              payload: { saleId: activeId, lines: allocations.slice(1).map((a) => ({ medId: line.medId, ...a })) },
              correlation: newCorrelation(),
            });
          }
          await refreshSale(activeId);
          await loadBoard();
          const input = lineQuantityInputs.current[line.lineId];
          if (input) input.value = String(allocations[0].qty);
        }
      } else {
        await setLineQuantity(line, soldDisplay, soldUnit);
        const input = lineQuantityInputs.current[line.lineId];
        if (input) input.value = String(soldDisplay);
      }
    } else {
      await mutateLine("sale.removeLine", { lineId: line.lineId });
    }

    if (desiredBase > totalAvailBase) {
      const shortfallBase = desiredBase - soldBase;
      const shortfallDisplay = unit === "strip" && pack > 1
        ? (soldUnit === "strip" ? next - soldDisplay : Math.ceil(shortfallBase / pack))
        : shortfallBase;
      const counterSlot = board.find((slot) => slot.sale?.saleId === activeId)?.slot ?? sale?.counter ?? null;
      const defaultName = linkedCustomer?.name || labelDraft.trim() || sale?.label || (counterSlot ? `Counter ${counterSlot}` : "Counter");
      setShortfallRequest({
        medId: line.medId,
        medName: line.medName,
        packSize: pack,
        unit,
        desiredDisplay: next,
        soldDisplay,
        soldUnit,
        shortfallDisplay,
        shortfallBase,
        customerName: defaultName,
      });
      setMessage(
        soldDisplay > 0
          ? `${line.medName}: only ${soldDisplay} ${soldUnit}${soldDisplay === 1 ? "" : "s"} in stock — confirm Request for remaining ${shortfallDisplay}.`
          : `${line.medName}: out of stock — confirm Request for ${shortfallDisplay}.`,
      );
    }
  }

  async function commitLineQuantity(line: SaleLineView, raw: string) {
    const next = Number(raw);
    if (!Number.isInteger(next) || next < 1) {
      const input = lineQuantityInputs.current[line.lineId];
      if (input) input.value = String(line.displayQty);
      setMessage("quantity must be a whole number of 1 or more");
      return;
    }
    if (next !== line.displayQty) await applyDesiredQuantity(line, next, line.saleUnit);
  }

  async function toggleLineUnit(line: SaleLineView) {
    const raw = lineQuantityInputs.current[line.lineId]?.value ?? String(line.displayQty);
    const parsed = Number(raw);
    const quantity = Number.isInteger(parsed) && parsed >= 1 ? parsed : line.displayQty;
    await applyDesiredQuantity(line, quantity, line.saleUnit === "strip" ? "tab" : "strip");
  }

  async function confirmShortfallRequest() {
    if (!shortfallRequest || savingShortfallReq) return;
    setSavingShortfallReq(true);
    const req = shortfallRequest;
    const customerName = req.customerName.trim() || "Walk-in";
    try {
      await sendCommand({
        name: "custorder.place",
        payload: {
          customerId: linkedCustomer?.customerId || null,
          customerName,
          medId: req.medId || null,
          medName: req.medName,
          qty: req.shortfallBase,
          note: `Shortfall at counter (wanted ${req.desiredDisplay}, sold ${req.soldDisplay})`,
          kind: "customer",
          sourceSaleId: activeId || null,
        },
        correlation: newCorrelation(),
      });
      setMessage(`Requested ${req.shortfallDisplay} ${req.unit}${req.shortfallDisplay === 1 ? "" : "s"} of ${req.medName} for ${customerName}.`);
      setShortfallRequest(null);
      window.requestAnimationFrame(() => searchInput.current?.focus());
    } catch (error) {
      setMessage("rejected: " + describe(error));
    } finally {
      setSavingShortfallReq(false);
    }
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
        setMessage("");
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

  async function searchCustomers(q: string) {
    setCustQuery(q);
    const trimmed = q.trim();
    if (!trimmed) {
      setCustHits([]);
      return;
    }
    try {
      const r = await runQuery<CustomerSearchHit[]>({ name: "customer.searchWithHousehold", params: { q: trimmed } });
      setCustHits(Array.isArray(r.data) ? r.data : []);
    } catch {
      setCustHits([]);
    }
  }

  async function attachCustomerHit(hit: CustomerSearchHit) {
    if (!activeId) return;
    const chosenBuyer = hit.matchedMember ? hit.matchedMember.name : hit.name;
    try {
      await sendCommand({
        name: "sale.setCustomer",
        payload: {
          saleId: activeId,
          customerId: hit.customerId,
          label: hit.name,
          buyerName: chosenBuyer,
          patientName: hit.name,
        },
        correlation: newCorrelation(),
      });
      setLinkedCustomer(hit);
      setDoctorDraft(hit.doctorName || "");
      setBuyerName(chosenBuyer);
      setPatientName(hit.name);
      setLabelDraft(hit.name);
      setCustQuery("");
      setCustHits([]);
      await loadBoard();
      if (hit.matchedMember && !hit.matchedMember.canBuyOnCredit) {
        setMessage(`${hit.matchedMember.name} is not enabled for household Udhaar — collect Cash/UPI.`);
      } else {
        setMessage("");
      }
    } catch (error) {
      setMessage(describe(error));
    }
  }

  async function clearLinkedCustomer() {
    if (!activeId) return;
    await sendCommand({
      name: "sale.setCustomer",
      payload: { saleId: activeId, customerId: null, label: "", buyerName: "", patientName: "" },
      correlation: newCorrelation(),
    }).catch(() => undefined);
    setLinkedCustomer(null);
    setBuyerName("");
    setPatientName("");
    setLabelDraft("");
    setPendingApproval(null);
    setRecallHits([]);
    setRecallHistoryLoaded(false);
    setMessage("");
    await refreshSale(activeId);
    await loadBoard();
  }

  async function loadCustomerHistory(customerId: string, q = "") {
    setRecallQuery(q);
    setRecallHistoryLoaded(false);
    try {
      const r = await runQuery<PurchaseRecallHit[]>({
        name: "customer.searchPurchaseHistory",
        params: { customerId, q: q.trim() },
      });
      setRecallHits(Array.isArray(r.data) ? r.data : []);
    } catch {
      setRecallHits([]);
    } finally {
      setRecallHistoryLoaded(true);
    }
  }

  async function openFamilyPastMeds(initialMode?: "details" | "existing" | "new") {
    setRecallOpen(true);
    setCustQuery("");
    setCustHits([]);
    setRecallQuery("");
    if (!doctors.length) {
      runQuery<DoctorView[]>({ name: "doctor.list", params: {} })
        .then((res) => setDoctors(Array.isArray(res.data) ? res.data : []))
        .catch(() => {});
    }
    if (initialMode) {
      setRecallMode(initialMode);
    } else if (linkedCustomer) {
      setRecallMode("details");
      await loadCustomerHistory(linkedCustomer.customerId, "");
    } else {
      setRecallMode("existing");
      setRecallHits([]);
      setRecallHistoryLoaded(false);
    }
  }

  async function selectExistingInRecall(hit: CustomerSearchHit) {
    await attachCustomerHit(hit);
    setRecallOpen(false);
    window.requestAnimationFrame(() => searchInput.current?.focus());
  }

  async function createNewCustomerFromRecall() {
    const name = newCustForm.name.trim();
    if (!name) { setMessage("Enter customer name."); return; }
    const docText = newCustForm.doctorName.trim();
    const matchedDoc = docText ? doctors.find((d) => d.name.toLowerCase() === docText.toLowerCase()) : undefined;
    try {
      const created = await sendCommand({
        name: "customer.upsert",
        payload: {
          name,
          phone: newCustForm.phone.trim() || null,
          address: newCustForm.buildingName.trim() || null,
          doctorId: matchedDoc?.doctorId || null,
          doctorName: docText || null,
          isPatient: false,
          remindOptIn: false,
        },
        correlation: newCorrelation(),
      });
      const cid = String(created.result.customerId);
      const hit: CustomerSearchHit = {
        customerId: cid,
        name,
        phone: newCustForm.phone.trim() || null,
        address: newCustForm.buildingName.trim() || null,
        buildingName: newCustForm.buildingName.trim(),
        doctorId: matchedDoc?.doctorId || null,
        doctorName: matchedDoc?.name || docText || null,
        balance: 0,
        oldestDays: 0,
        accountType: "individual",
        creditMode: "open",
        softWarningAmount: 0,
        allowWhenOwnerAway: true,
        ownerGuidance: "",
        householdMembers: [],
        matchedMember: null,
      };
      setNewCustForm({ name: "", phone: "", buildingName: "", doctorName: "" });
      await attachCustomerHit(hit);
      setRecallOpen(false);
      window.requestAnimationFrame(() => searchInput.current?.focus());
    } catch (error) {
      setMessage("rejected: " + describe(error));
    }
  }

  async function saveCustomerDoctor(rawDoctor: string) {
    if (!linkedCustomer) return;
    const nextDoc = rawDoctor.trim();
    if (nextDoc === (linkedCustomer.doctorName || "")) return;
    const matchedDoc = nextDoc ? doctors.find((d) => d.name.toLowerCase() === nextDoc.toLowerCase()) : undefined;
    try {
      await sendCommand({
        name: "customer.upsert",
        payload: {
          customerId: linkedCustomer.customerId,
          name: linkedCustomer.name,
          phone: linkedCustomer.phone,
          address: linkedCustomer.address,
          doctorId: matchedDoc?.doctorId || null,
          doctorName: nextDoc || null,
          accountType: linkedCustomer.accountType,
          creditMode: linkedCustomer.creditMode,
          softWarningAmount: linkedCustomer.softWarningAmount,
          allowWhenOwnerAway: linkedCustomer.allowWhenOwnerAway,
          ownerGuidance: linkedCustomer.ownerGuidance,
        },
        correlation: newCorrelation(),
      });
      setLinkedCustomer({
        ...linkedCustomer,
        doctorId: matchedDoc?.doctorId || null,
        doctorName: matchedDoc?.name || nextDoc || null,
      });
    } catch (error) {
      setMessage("rejected: " + describe(error));
    }
  }

  async function openFamilyDetailsModal(customerId: string) {
    setFamilyModalOpen(true);
    setSelectedFamilyMember(null);
    setMemberMeds([]);
    try {
      const res = await runQuery<FamilyDetailsView | null>({
        name: "customer.getFamilyDetails",
        params: { customerId },
      });
      setFamilyDetails(res.data ?? null);
    } catch (error) {
      setFamilyDetails(null);
      setMessage(describe(error));
    }
  }

  async function selectFamilyMemberRow(member: FamilyMemberBalance) {
    if (!familyDetails) return;
    setSelectedFamilyMember(member);
    setMemberMedsLoading(true);
    try {
      const res = await runQuery<PurchaseRecallHit[]>({
        name: "customer.searchPurchaseHistory",
        params: { customerId: familyDetails.customerId, memberName: member.name, q: "" },
      });
      setMemberMeds(Array.isArray(res.data) ? res.data : []);
    } catch {
      setMemberMeds([]);
    } finally {
      setMemberMedsLoading(false);
    }
  }

  function reqLineAmount(item: { qty: number; packSize: number; unit: "strip" | "tab" | "unit"; mrp: number }): number {
    if (item.mrp <= 0 || item.qty <= 0) return 0;
    if (item.unit === "tab" && item.packSize > 1) return Math.round((item.qty * item.mrp) / item.packSize);
    return item.qty * item.mrp;
  }

  async function openQuickRequestPanel() {
    const next = !quickReqOpen;
    setQuickReqOpen(next);
    if (next) {
      const cid = linkedCustomer?.customerId ?? "";
      const cname = linkedCustomer?.name || labelDraft.trim();
      setReqCustId(cid);
      setReqCustName(cname);
      setReqCustQuery(cname);
      setReqCustHits([]);
      setReqUpfrontPaid(false);
      setReqPaidRupees("");
      if (cid) {
        try {
          const hist = await runQuery<PurchaseRecallHit[]>({
            name: "customer.searchPurchaseHistory",
            params: { customerId: cid, q: "" },
          });
          const seen = new Set<string>();
          const unique: PurchaseRecallHit[] = [];
          for (const h of hist.data ?? []) {
            if (!seen.has(h.brand)) {
              seen.add(h.brand);
              unique.push(h);
            }
          }
          setReqPastMeds(unique.slice(0, 5));
        } catch {
          setReqPastMeds([]);
        }
      } else {
        setReqPastMeds([]);
      }
    }
  }

  async function onReqCustomerInput(val: string) {
    setReqCustQuery(val);
    setReqCustName(val);
    setReqCustId("");
    if (!val.trim()) {
      setReqCustHits([]);
      setReqPastMeds([]);
      return;
    }
    try {
      const r = await runQuery<CustomerSearchHit[]>({ name: "customer.searchWithHousehold", params: { q: val.trim() } });
      const hits = Array.isArray(r.data) ? r.data : [];
      setReqCustHits(hits);
      const exact = hits.find((h) => h.name.toLowerCase() === val.trim().toLowerCase());
      if (exact) {
        await selectReqCustomer(exact);
      }
    } catch {
      setReqCustHits([]);
    }
  }

  async function selectReqCustomer(hit: CustomerSearchHit) {
    setReqCustId(hit.customerId);
    setReqCustName(hit.name);
    setReqCustQuery(hit.name);
    setReqCustHits([]);
    try {
      const hist = await runQuery<PurchaseRecallHit[]>({
        name: "customer.searchPurchaseHistory",
        params: { customerId: hit.customerId, q: "" },
      });
      const seen = new Set<string>();
      const unique: PurchaseRecallHit[] = [];
      for (const h of hist.data ?? []) {
        if (!seen.has(h.brand)) {
          seen.add(h.brand);
          unique.push(h);
        }
      }
      setReqPastMeds(unique.slice(0, 5));
    } catch {
      setReqPastMeds([]);
    }
  }

  async function onReqMedSearch(val: string) {
    setQuickReqMed(val);
    if (!val.trim()) {
      setReqMedMatches([]);
      return;
    }
    try {
      const r = await runQuery<ResolveResult>({ name: "search.resolve", params: { q: val.trim() } });
      const all = [...(r.data?.exact ?? []), ...(r.data?.substitute?.candidates ?? [])];
      const seen = new Set<string>();
      const dedup: MedView[] = [];
      for (const m of all) {
        if (!seen.has(m.productId)) {
          seen.add(m.productId);
          dedup.push(m);
        }
      }
      setReqMedMatches(dedup.slice(0, 10));
    } catch {
      setReqMedMatches([]);
    }
  }

  function addReqLine(med: { medId: string; medName: string; packSize: number; form?: string; mrp?: number }) {
    const pack = Math.max(med.packSize || 1, 1);
    const unit: "strip" | "tab" | "unit" = pack > 1 ? "strip" : "unit";
    const mrp = Math.max(0, Math.round(med.mrp ?? 0));
    setReqItems((cur) => {
      const existing = cur.findIndex((i) =>
        (med.medId && i.medId === med.medId) || i.medName.toLowerCase() === med.medName.toLowerCase()
      );
      if (existing >= 0) {
        const next = [...cur];
        next[existing] = { ...next[existing], qty: next[existing].qty + 1, mrp: next[existing].mrp || mrp };
        return next;
      }
      return [...cur, { medId: med.medId, medName: med.medName, qty: 1, packSize: pack, unit, mrp }];
    });
    setQuickReqMed("");
    setReqMedMatches([]);
  }

  async function submitQuickRequest() {
    const pendingLines = [...reqItems];
    if (quickReqMed.trim()) {
      const firstMatch = reqMedMatches.find((m) => m.brand.toLowerCase() === quickReqMed.trim().toLowerCase()) ?? reqMedMatches[0];
      pendingLines.push({
        medId: firstMatch?.productId ?? "",
        medName: firstMatch?.brand ?? quickReqMed.trim(),
        qty: 1,
        packSize: Math.max(firstMatch?.packSize || 1, 1),
        unit: (firstMatch?.packSize ?? 1) > 1 ? "strip" : "unit",
        mrp: firstMatch?.bestBatch?.mrp ?? firstMatch?.lastMrp ?? 0,
      });
    }
    if (pendingLines.length === 0) {
      setMessage("Add at least one medicine to the request list.");
      return;
    }
    const cust = (reqCustName || reqCustQuery).trim() || "General";
    const listTotal = pendingLines.reduce((sum, it) => sum + reqLineAmount(it), 0);
    const totalUpfrontPaise = reqUpfrontPaid
      ? Math.max(0, Math.round((Number(reqPaidRupees || (listTotal / 100)) || 0) * 100))
      : 0;
    let remainingUpfront = totalUpfrontPaise;
    try {
      for (let i = 0; i < pendingLines.length; i += 1) {
        const line = pendingLines[i];
        const baseUnits = line.unit === "strip" && line.packSize > 1 ? line.qty * line.packSize : line.qty;
        const lineEst = reqLineAmount(line);
        let linePaid = 0;
        if (reqUpfrontPaid) {
          if (i === pendingLines.length - 1) linePaid = remainingUpfront;
          else {
            linePaid = listTotal > 0 ? Math.min(remainingUpfront, lineEst) : 0;
            remainingUpfront = Math.max(0, remainingUpfront - linePaid);
          }
        }
        await sendCommand({
          name: "custorder.place",
          payload: {
            customerId: reqCustId || "",
            customerName: cust,
            medId: line.medId,
            medName: line.medName,
            qty: Math.max(1, baseUnits),
            unit: line.unit,
            packSize: line.packSize,
            displayQty: line.qty,
            estimatedMrp: line.mrp,
            upfrontPaid: reqUpfrontPaid,
            paidAmount: linePaid,
            kind: "customer",
            note: `Requested ${line.qty} ${line.unit}(s)${reqUpfrontPaid ? ` · Upfront paid ${money(linePaid)}` : ""}`,
          },
          correlation: newCorrelation(),
        });
      }
      setReqItems([]);
      setQuickReqMed("");
      setReqMedMatches([]);
      setReqUpfrontPaid(false);
      setReqPaidRupees("");
      setQuickReqOpen(false);
      setMessage(`Saved ${pendingLines.length} request${pendingLines.length === 1 ? "" : "s"} for ${cust} — added to Deliveries & Buying.`);
    } catch (error) {
      setMessage(describe(error));
    }
  }

  async function requestOwnerApproval() {
    if (!activeId || !sale || !linkedCustomer) return;
    try {
      const r = await sendCommand({
        name: "udhar.requestApproval",
        payload: {
          customerId: linkedCustomer.customerId,
          saleId: activeId,
          amount: sale.total,
          buyerName: buyerName || linkedCustomer.name,
          reason: "Owner approval requested from counter",
        },
        correlation: newCorrelation(),
      });
      const reviewId = String(r.result.reviewId);
      setPendingApproval({ reviewId, customerName: linkedCustomer.name, amount: sale.total, status: "pending" });
      setMessage(`WhatsApp Yes/No approval request sent to Owner for ${linkedCustomer.name}.`);
    } catch (error) {
      setMessage("rejected: " + describe(error));
    }
  }

  async function checkApprovalAndSettle() {
    if (!pendingApproval) return;
    try {
      const r = await runQuery<CreditReviewItem[]>({ name: "udhar.getReviewQueue", params: {} });
      const row = (r.data ?? []).find((x) => x.reviewId === pendingApproval.reviewId);
      if (!row || row.status === "pending") {
        setMessage("Still waiting for Owner Yes/No decision (check Udhaar -> Owner Review or WhatsApp).");
        return;
      }
      if (row.status === "declined") {
        setPendingApproval({ ...pendingApproval, status: "declined" });
        setMessage("Owner declined Udhaar for this sale — switch payment to Paid.");
        return;
      }
      setPendingApproval({ ...pendingApproval, status: "approved" });
      await printBill(undefined, false, pendingApproval.reviewId);
    } catch (error) {
      setMessage(describe(error));
    }
  }

  async function printBill(mode?: PaperMode, saveOnly = false, overrideApprovalId?: string) {
    if (savingBillRef.current) return;
    if (pendingDiscounts.current.size) { setMessage("Wait for the bill amount to update."); return; }
    if (!activeId || !sale || sale.lines.length === 0) { setMessage("nothing to settle"); return; }
    const resolvedBuyer = buyerName === "__new_family__" ? newBuyerFullName.trim() : buyerName.trim();
    if (buyerName === "__new_family__") {
      if (!resolvedBuyer || resolvedBuyer.split(/\s+/).length < 2) {
        setMessage("Enter the family member's full name (First + Last) and relationship before saving.");
        return;
      }
      if (!newBuyerRelation.trim()) {
        setMessage("Select or enter the family member's relationship status.");
        return;
      }
    }
    const saleId = activeId;
    const method = paymentChoice ?? "paid";
    setPaymentChoices((current) => ({ ...current, [saleId]: method }));
    savingBillRef.current = true;
    setSavingBill(true);
    try {
      const snapshot = sale;
      saveCorrelations.current[saleId] ??= newCorrelation();
      const response = await sendCommand({ name: "sale.settle", payload: { saleId, method, saveOnly: true,
        customerId: linkedCustomer?.customerId || sale.customerId || null,
        customerName: linkedCustomer?.name || labelDraft.trim(),
        buyerName: resolvedBuyer,
        buyerRelation: buyerName === "__new_family__" ? newBuyerRelation.trim() : "",
        learnHouseholdMember: buyerName === "__new_family__" ? rememberBuyer : false,
        patientName: patientName.trim(),
        collectorName: resolvedBuyer,
        approvalId: overrideApprovalId || (pendingApproval?.status === "approved" ? pendingApproval.reviewId : ""),
        customerAddress: receiptDetails[saleId]?.address || "",
        prescriber: receiptDetails[saleId]?.doctor || "" }, correlation: saveCorrelations.current[saleId] });
      const billNo = String(response.result.billNo || saleId);
      setBill({ ...snapshot, billNo, method, status: "settled", total: Number(response.result.total) });
      if (!saveOnly) { setPrintMode(mode); setSavedBillId(saleId); }
      const extra = response.result.udharBalance !== undefined ? ` · udhaar ${money(Number(response.result.udharBalance))}` : "";
      const flagged = response.result.flaggedForOwnerReview ? " · noted for Owner evening review" : "";
      const unverified = (response.result.unverified as { medName: string; batchNo: string }[] | undefined) ?? [];
      const unchecked = unverified.length
        ? ` · ${unverified.map((u) => `${u.medName} batch ${u.batchNo}`).join(", ")} not checked against the goods yet — check it first if the customer wants a printed bill`
        : "";
      setMessage(`Bill ${billNo} saved · ${money(Number(response.result.total))}${extra}${flagged}${unchecked}`);
      setPendingApproval(null);
      setBuyerName("");
      setPatientName("");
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
      delete saveCorrelations.current[saleId];
      if (error && typeof error === "object" && "code" in error && (error as Rejection).code === "OWNER_APPROVAL_REQUIRED") {
        setMessage("Owner approval required for Udhaar — click Request Owner Approval (WhatsApp) or switch to Paid.");
        if (!pendingApproval && linkedCustomer) {
          setPendingApproval({ reviewId: "", customerName: linkedCustomer.name, amount: sale.total, status: "needed" });
        }
      } else {
        setMessage("rejected: " + describe(error));
      }
    } finally {
      savingBillRef.current = false;
      setSavingBill(false);
    }
  }

  function addToBuyList(medicine: MedView) {
    setBuyList((current) => current.some((item) => item.productId === medicine.productId)
      ? current
      : [...current, { productId: medicine.productId, brand: medicine.brand, molecule: medicine.molecule, strength: medicine.strength }]);
    const cust = labelDraft.trim();
    void sendCommand({
      name: "custorder.place",
      payload: {
        medId: medicine.productId,
        medName: medicine.brand,
        qty: Math.max(medicine.packSize || 1, 1),
        customerName: cust,
        kind: cust ? "customer" : "catch",
      },
      correlation: newCorrelation(),
    }).catch(() => undefined);
    setMessage(`${medicine.brand} added to today’s buy list`);
  }

  async function handleCounterVoiceCommand(heard: string): Promise<boolean> {
    const clean = heard.trim().toLowerCase().replace(/[.?!]+$/, "").trim();
    if (!clean) return false;

    if (/^(?:show\s+(?:the\s+)?(?:current\s+)?total|what\s+is\s+(?:the\s+)?total|current\s+total)$/.test(clean)) {
      setDetailPanel("totals");
      const count = sale?.lines.length ?? 0;
      setMessage(`Current bill total: ${money(sale?.total ?? 0)} across ${count} item${count === 1 ? "" : "s"}.`);
      return true;
    }

    if (/^(?:remove|delete)\s+(?:the\s+)?last\s+(?:item|line|medicine)$/.test(clean)) {
      const lines = sale?.lines ?? [];
      if (!lines.length) {
        setMessage("No items on this bill to remove.");
        return true;
      }
      await removeLine(lines[lines.length - 1]);
      return true;
    }

    if (/^(?:cancel|clear)\s+(?:the\s+)?(?:draft|bill|sale)$/.test(clean)) {
      if (activeId && sale?.lines.length) {
        await sendCommand({ name: "sale.void", payload: { saleId: activeId, reason: "cancelled draft" }, correlation: newCorrelation() });
        const rows = await loadBoard();
        await openNextFree(rows);
      }
      setMessage("Draft cancelled.");
      return true;
    }

    if (/^show\s+(?:the\s+)?batch(?:es|\s+options)?(?:\s+for\s+this\s+medicine)?$/.test(clean)) {
      const target = selectedLine ?? sale?.lines[sale.lines.length - 1] ?? null;
      if (!target) {
        setMessage("Select or add a medicine first to view batch options.");
        return true;
      }
      const held = medBatches[target.medId]
        ?? ((await runQuery<HeldBatch[]>({ name: "inventory.getProductBatches", params: { medId: target.medId, merge: true } })).data ?? []);
      setPendingBatch({
        medicine: {
          productId: target.medId,
          brand: target.medName,
          molecule: selectedProduct?.molecule ?? "",
          strength: selectedProduct?.strength ?? "",
          form: selectedProduct?.form ?? "tablet",
          schedule: selectedProduct?.schedule ?? "otc",
          packSize: target.packSize,
          inStock: held.length > 0,
          bestBatch: null,
        },
        batches: held,
        options: { qty: target.displayQty, unit: target.saleUnit },
        lineId: target.lineId,
      });
      setMessage(`Batch options for ${target.medName}.`);
      return true;
    }

    const qtyMatch = /^(?:change|set|update)\s+quantity\s+to\s+([a-z0-9]+)(?:\s+(strip|strips|tab|tabs|tablet|tablets))?$/.exec(clean);
    if (qtyMatch) {
      const wordMap: Record<string, number> = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, ek: 1, do: 2, teen: 3, char: 4, paanch: 5 };
      const n = Number(qtyMatch[1]) || wordMap[qtyMatch[1]] || 0;
      const target = selectedLine ?? sale?.lines[sale.lines.length - 1] ?? null;
      if (!target || n < 1) {
        setMessage(target ? "Enter a valid quantity of 1 or more." : "No medicine selected to change quantity.");
        return true;
      }
      const u = qtyMatch[2] ? (qtyMatch[2].startsWith("strip") ? "strip" : "tab") : target.saleUnit;
      await setLineQuantity(target, n, u);
      setMessage("");
      return true;
    }

    const checkMatch = /^check(?:\s+stock(?:\s+of|\s+for)?)?\s+(.+)$/.exec(clean);
    if (checkMatch) {
      const medQuery = checkMatch[1].trim();
      try {
        const res = await runQuery<AvailabilityView>({ name: "inventory.checkAvailability", params: { q: medQuery } });
        setAvailability(res.data);
        setResultsOpen(false);
        if (res.data.found) {
          const pack = Math.max(res.data.packSize || 1, 1);
          const usableStrips = Math.floor(res.data.usableOnHand / pack);
          setMessage(`${res.data.brand}: ${usableStrips} usable ${pack > 1 ? "strip(s)" : "unit(s)"} on hand`
            + (res.data.reservedUnits > 0 ? ` · ${res.data.reservedUnits} units reserved` : "")
            + (res.data.incomingUnits > 0 ? ` · ${Math.ceil(res.data.incomingUnits / pack)} incoming` : ""));
        } else {
          setMessage(`Checked “${medQuery}” — not in stock; you can log a pending customer request.`);
        }
      } catch (e) {
        setMessage(describe(e));
      }
      return true;
    }

    return false;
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

  // The search sits on the bill's last line, so its list is placed against the screen, not the table
  // (which clips), and opens upward when there is more room above.
  const [resultsBox, setResultsBox] = useState<{ left: number; width: number; top?: number; bottom?: number; maxHeight: number } | null>(null);
  useLayoutEffect(() => {
    if (!showingResults) { setResultsBox(null); return; }
    const place = () => {
      const anchor = searchArea.current?.getBoundingClientRect();
      if (!anchor) return;
      const below = window.innerHeight - anchor.bottom - 12;
      const above = anchor.top - 12;
      const cap = Math.max(window.innerHeight * 0.5, 240);
      const open = below >= 280 || below >= above
        ? { top: anchor.bottom + 4, maxHeight: Math.min(below, cap) }
        : { bottom: window.innerHeight - anchor.top + 4, maxHeight: Math.min(above, cap) };
      setResultsBox({ left: anchor.left, width: anchor.width, ...open });
    };
    place();
    window.addEventListener("resize", place);
    const scroller = billScroll.current;
    scroller?.addEventListener("scroll", place);
    return () => { window.removeEventListener("resize", place); scroller?.removeEventListener("scroll", place); };
  }, [showingResults, sale?.lines.length, results]);

  // After a medicine is added the new empty line has to be in view with the cursor on it.
  useEffect(() => { searchArea.current?.scrollIntoView?.({ block: "nearest" }); }, [sale?.lines.length, activeId]);
  const productMeta = selectedProduct ? `${selectedProduct.molecule} ${fmtStrength(selectedProduct.strength)}`.trim() : "—";
  const purchaseUnit = selectedLine && selectedLine.packSize > 1 ? "strip" : "pack";
  const purchaseKnown = selectedBatch?.purchaseRateKnown ?? Boolean(selectedBatch?.purchaseRate);
  const purchaseTitle = `Buy price for 1 full ${purchaseUnit}, before GST.` + (selectedBatch?.purchaseGstBps != null && selectedBatch.effectivePurchaseCost != null
    ? ` With ${selectedBatch.purchaseGstBps / 100}% recorded GST it costs ${money(selectedBatch.effectivePurchaseCost)} per ${purchaseUnit}. Before tax credit or other unrecorded adjustments; not a profit or minimum selling price.`
    : " Cost with GST is unknown until GST is recorded; no tax rate is assumed.");

  const searchLine = (
          <RequestLine
            disabled={!activeId}

            inputRef={searchInput}
            value={query}
            onValueChange={(value) => onSearch(value)}
            onFocus={() => { if (query.trim() && results) { resultsOpenIntent.current = true; setResultsOpen(true); } }}
            ariaLabel="Find medicine"
            ariaExpanded={showingResults}
            ariaControls={showingResults ? "medicine-results" : undefined}
            ariaActivedescendant={showingResults && searchChoices[highlightedResult] ? `medicine-option-${highlightedResult}` : undefined}
            onKeyDown={(event) => {
              if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.nativeEvent.isComposing) return true;
              if ((event.key === "ArrowDown" || event.key === "ArrowUp") && query.trim() && !picked) {
                event.preventDefault();
                if (!searchChoices.length) return true;
                resultsOpenIntent.current = true;
                setResultsOpen(true);
                const current = showingResults ? highlightedResult : -1;
                const next = current < 0 ? (event.key === "ArrowDown" ? 0 : searchChoices.length - 1)
                  : Math.max(0, Math.min(searchChoices.length - 1, current + (event.key === "ArrowDown" ? 1 : -1)));
                setHighlightedResult(next);
                return true;
              }
              if ((event.key === "ArrowDown" || event.key === "ArrowUp") && !query.trim() && !picked && sale?.lines.length) {
                event.preventDefault();
                focusBillLine(selectedLine?.lineId ?? sale.lines[0].lineId);
                return true;
              }
              if (event.key === "Enter") {
                if (picked) {
                  event.preventDefault();
                  void addMedicine(picked, patient, prescriber, pickedRequest ?? {});
                  return true;
                }
                if (showingResults && searchChoices.length) {
                  event.preventDefault();
                  void chooseMedicine(searchChoices[highlightedResult] ?? searchChoices[0]);
                  return true;
                }
                if (showingResults && !searchChoices.length) {
                  event.preventDefault();
                  return true;
                }
                window.clearTimeout(debounce.current);
                searchSequence.current += 1;
                resultsOpenIntent.current = false;
                setResultsOpen(false);
                return false;
              }
              return false;
            }}
            onMessage={(msg) => {
              window.clearTimeout(debounce.current);
              searchSequence.current += 1;
              resultsOpenIntent.current = false;
              setResultsOpen(false);
              setMessage(msg);
            }}
            onCommand={(heard) => handleCounterVoiceCommand(heard)}
            onChoose={(candidate) => {
              window.clearTimeout(debounce.current);
              searchSequence.current += 1;
              resultsOpenIntent.current = false;
              setResultsOpen(false);
              setAvailability(null);
              void applySpoken(candidate);
            }}
          />
  );

  const printControls = (
          <div className="billing__printcontrols">
            <button type="button" className="btn btn--sm" title={discountPending ? "Updating amount" : "Save bill without printing"} disabled={!sale?.lines.length || discountPending || savingBill} onClick={() => printBill(undefined, true)}><Save size={15} />Save bill</button>
            <button type="button" className="billing__print" title={discountPending ? "Updating amount" : "Save bill, assign number and print"} disabled={!sale?.lines.length || discountPending || savingBill} onClick={() => printBill()}><PrintIcon />{savingBill ? "Saving..." : "Save & Print"}</button>
            {plainPaperEnabled && <button type="button" className="btn btn--sm" disabled={!sale?.lines.length || savingBill || discountPending} onClick={() => printBill("plain")}><PrintIcon />Plain Paper</button>}
          </div>
  );

  const resultsList = searched && results && resultsOpen ? (
          <div id="medicine-results" className="billing__results" role="listbox" aria-label="Medicine results" ref={resultScroll}
            style={resultsBox ? { left: resultsBox.left, width: resultsBox.width, top: resultsBox.top ?? "auto", bottom: resultsBox.bottom ?? "auto", maxHeight: resultsBox.maxHeight } : { visibility: "hidden" }}>
            {onRack.length > 0 && <section className="billing__resultgroup">
              <h4>On your rack now</h4>
              {onRack.map((medicine, index) => <button key={medicine.productId} id={`medicine-option-${index}`}
                ref={(element) => { resultRows.current[index] = element; }} role="option" aria-selected={highlightedResult === index}
                tabIndex={-1} className="billing__result" onMouseEnter={() => setHighlightedResult(index)}
                onMouseDown={(event) => event.preventDefault()} onClick={() => void chooseMedicine(medicine)}>
                <span><b>{medicine.brand}</b><small>{medicine.molecule} {fmtStrength(medicine.strength)}</small></span>
                <span className="billing__resultmeta"><b>{money(medicine.bestBatch?.mrp ?? 0)}</b><small>Shelf <em>{shelf(medicine.bestBatch?.locationId)}</em></small></span>
              </button>)}
            </section>}
            {substitute && substituteOnRack.length > 0 && <section className="billing__resultgroup billing__resultgroup--sub">
              <h4>Same salt, other brand</h4>
              {substituteOnRack.map((medicine, index) => <button key={medicine.productId} id={`medicine-option-${onRack.length + index}`}
                ref={(element) => { resultRows.current[onRack.length + index] = element; }} role="option" aria-selected={highlightedResult === onRack.length + index}
                tabIndex={-1} className="billing__result" onMouseEnter={() => setHighlightedResult(onRack.length + index)}
                onMouseDown={(event) => event.preventDefault()} onClick={() => void chooseMedicine(medicine)}>
                <span><b>{medicine.brand}</b><small>{substitute.molecule} {fmtStrength(medicine.strength)}</small></span>
                <span className="billing__resultmeta"><b>{money(medicine.bestBatch?.mrp ?? 0)}</b><small>Shelf <em>{shelf(medicine.bestBatch?.locationId)}</em></small></span>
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
  ) : null;

  return (
    <div className="billing">
      <div className="billing__board" aria-label="Counters">
        {board.map(({ slot, sale: row }) => row ? (
          <button key={slot} className={`billing__counter billing__counter--busy billing__counter--${slot % 2 ? "odd" : "even"}${row.saleId === activeId ? " is-active" : ""}`} aria-current={row.saleId === activeId ? "true" : undefined} onClick={() => switchTo(row)}>
            <span className="billing__countername">{row.label || `Counter ${slot}`}</span>
            <span className="billing__countertotal">{money(row.total)}</span>
            <span className="billing__counteritems">{row.itemCount} item{row.itemCount === 1 ? "" : "s"}</span>
          </button>
        ) : (
          <button key={slot} className={`billing__counter billing__counter--free billing__counter--${slot % 2 ? "odd" : "even"}`} onClick={() => openCounter(slot)}>
            <span className="billing__countername">Counter {slot}</span>
            <span className="billing__counteropen">+ open</span>
          </button>
        ))}
        <button
          type="button"
          className="billing__addcounter"
          onClick={() => void addCounter()}
          title="Open an extra counter"
        >
          <span className="billing__addcounter-plus" aria-hidden="true">+</span>
          <span>Add Counter</span>
        </button>
      </div>

      <div className="billing__entrywrap">
        {picked && isScheduled(picked.schedule) && <div className="billing__capture">
          <b>H1 register · {picked.brand}</b>
          <input placeholder="patient" value={patient} onChange={(event) => setPatient(event.target.value)} />
          <input placeholder="prescriber" value={prescriber} onChange={(event) => setPrescriber(event.target.value)} />
          <PrescriptionPanel patient={patient} med={picked} choice={rxChoice} onChoice={setRxChoice} />
          <button disabled={!patient || !prescriber} onClick={() => { void addScheduled(); }}>Add to register and bill</button>
        </div>}

        {availability && (
          <div className="billing__capture" role="region" aria-label={`Availability check for ${availability.brand || availability.query}`}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap", width: "100%" }}>
              <div>
                <b>{availability.found ? availability.brand : `“${availability.query}” (not in catalogue)`}</b>
                {availability.molecule && <small className="muted"> · {availability.molecule} {availability.strength} ({availability.form})</small>}
                <div style={{ fontSize: "0.84rem", marginTop: "2px" }}>
                  Usable stock: <b className={availability.usableOnHand > 0 ? "ok" : "bad"}>
                    {availability.packSize > 1 ? `${Math.floor(availability.usableOnHand / availability.packSize)} strips (${availability.usableOnHand} units)` : `${availability.usableOnHand} units`}
                  </b>
                  {availability.reservedUnits > 0 && (
                    <span> · Reserved for customer(s): <b>{availability.reservedUnits} units</b> ({availability.reservedFor.join(", ")})</span>
                  )}
                  {availability.incomingUnits > 0 && (
                    <span> · Confirmed incoming PO: <b>{Math.ceil(availability.incomingUnits / Math.max(availability.packSize, 1))} strip(s)</b></span>
                  )}
                  {availability.openRequestUnits > 0 && (
                    <span> · Pending customer requests: <b>{availability.openRequestUnits} units</b></span>
                  )}
                </div>
                {availability.batches.length > 0 && (
                  <div className="muted" style={{ fontSize: "0.78rem", marginTop: "2px" }}>
                    Recorded batches: {availability.batches.map((b) => `${b.batchNo} (exp ${fmtExp(b.exp)}, MRP ${money(b.mrp)}, qty ${b.qty})`).join(" · ")}
                  </div>
                )}
              </div>
              <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" }}>
                {availability.found && availability.usableOnHand > 0 && (
                  <button
                    type="button"
                    className="btn btn--sm btn--primary"
                    onClick={() => {
                      const med: MedView = {
                        productId: availability.productId,
                        brand: availability.brand,
                        molecule: availability.molecule,
                        strength: availability.strength,
                        form: availability.form,
                        schedule: availability.schedule,
                        packSize: availability.packSize,
                        inStock: true,
                        bestBatch: null,
                      };
                      setAvailability(null);
                      void addMedicine(med);
                    }}
                  >
                    + Add 1 {availability.packSize > 1 ? "strip" : "unit"} to bill
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn--sm"
                  onClick={async () => {
                    const cust = labelDraft.trim();
                    const pack = Math.max(availability.packSize || 1, 1);
                    await sendCommand({
                      name: "custorder.place",
                      payload: {
                        medId: availability.productId || "",
                        medName: availability.brand || availability.query,
                        qty: pack,
                        customerName: cust,
                        kind: cust ? "customer" : "catch",
                      },
                      correlation: newCorrelation(),
                    }).catch(() => undefined);
                    setMessage(`Created pending customer request for ${availability.brand || availability.query} (distinct from PO and sale).`);
                    setAvailability(null);
                  }}
                >
                  + Create pending customer request
                </button>
                <button type="button" className="btn btn--sm btn--ghost" onClick={() => setAvailability(null)}>Close</button>
              </div>
            </div>
          </div>
        )}

        {pendingBatch && <BatchPicker
          medId={pendingBatch.medicine.productId}
          title={pendingBatch.medicine.brand}
          batches={pendingBatch.batches}
          pack={pendingBatch.medicine.packSize}
          onCancel={() => { setPendingBatch(null); setMessage(""); searchInput.current?.focus(); }}
          onPick={(batch) => {
            if (pendingBatch.lineId) {
              const lid = pendingBatch.lineId;
              setPendingBatch(null);
              void mutateLine("sale.selectBatch", { lineId: lid, batchId: batch.batchId });
            } else {
              void addMedicine(pendingBatch.medicine, pendingBatch.patient, pendingBatch.prescriber, { ...pendingBatch.options, batchId: batch.batchId });
            }
          }} />}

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
        <header className="billing__gridhead">
          <h3>Counter {activeSlot ?? "—"}</h3>
          <div className="billing__custbadge">
            <button
              type="button"
              className="btn btn--sm"
              title={linkedCustomer ? `Customer: ${linkedCustomer.name}` : "No customer selected — click to select or add customer"}
              onClick={() => void openFamilyPastMeds(linkedCustomer ? "details" : "existing")}
            >
              {linkedCustomer?.name || sale?.label || "General"}
            </button>
            {linkedCustomer && (
              <button
                type="button"
                className="btn btn--sm btn--ghost"
                aria-label="Clear customer"
                title="Reset to General"
                onClick={() => void clearLinkedCustomer()}
              >
                ×
              </button>
            )}
          </div>
          <button
            type="button"
            className="btn btn--sm"
            title="Customer details, family members & past medicines"
            onClick={() => void openFamilyPastMeds()}
          >
            Family / Past Meds
          </button>
          <button
            type="button"
            className="btn btn--sm"
            title="Log customer medicine request"
            onClick={() => void openQuickRequestPanel()}
          >
            + Request
          </button>
          <output className="billing__status" title={message}>{message}</output>
          {printControls}
        </header>

        {linkedCustomer && (
          <div className="billing__memstrip" role="region" aria-label="Customer memory strip">
            <span>
              <b>{linkedCustomer.name}</b>
              {linkedCustomer.accountType === "shared_household" ? " (Shared Household)" : ""}
              {" · "}Udhaar:{" "}
              <b className={linkedCustomer.balance > 0 ? "bad" : "ok"}>
                {linkedCustomer.balance > 0 ? money(linkedCustomer.balance) : "Clear"}
              </b>
              {linkedCustomer.oldestDays > 0 ? ` (${linkedCustomer.oldestDays}d old)` : ""}
            </span>
            {(linkedCustomer.softWarningAmount > 0 && (linkedCustomer.balance + (sale?.total ?? 0)) > linkedCustomer.softWarningAmount) || linkedCustomer.oldestDays >= 30 ? (
              <span className="pill pill--short_dated">
                Soft warning{linkedCustomer.oldestDays >= 30 ? " · overdue balance" : ""} — staff discretion allowed
              </span>
            ) : null}
            {linkedCustomer.ownerGuidance && (
              <span className="muted" title={linkedCustomer.ownerGuidance}>Note: {linkedCustomer.ownerGuidance}</span>
            )}
            <label style={{ display: "inline-flex", alignItems: "center", gap: "4px", marginLeft: "auto" }}>
              <span>Buyer:</span>
              <select
                aria-label="Who is buying at the counter"
                value={buyerName}
                onChange={(e) => setBuyerName(e.target.value)}
              >
                <option value={linkedCustomer.name}>{linkedCustomer.name} (Self)</option>
                {linkedCustomer.householdMembers.map((m) => (
                  <option key={m.memberId} value={m.name}>
                    {m.name} ({m.relation || "Family"}{m.canBuyOnCredit ? "" : " — no Udhaar"})
                  </option>
                ))}
                <option value="__new_family__">+ New family member (full name &amp; relation)</option>
                <option value="Unregistered relative (Cash/UPI only)">Unregistered relative (Cash/UPI only)</option>
              </select>
            </label>
            {buyerName === "__new_family__" && (
              <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
                <input
                  placeholder="Full name (First + Last)"
                  style={{ width: "165px" }}
                  value={newBuyerFullName}
                  onChange={(e) => setNewBuyerFullName(e.target.value)}
                />
                <select value={newBuyerRelation} onChange={(e) => setNewBuyerRelation(e.target.value)}>
                  <option value="Son">Son</option>
                  <option value="Daughter">Daughter</option>
                  <option value="Wife">Wife</option>
                  <option value="Husband">Husband</option>
                  <option value="Father">Father</option>
                  <option value="Mother">Mother</option>
                  <option value="Brother">Brother</option>
                  <option value="Sister">Sister</option>
                  <option value="Caregiver">Caregiver</option>
                </select>
                <label style={{ display: "inline-flex", alignItems: "center", gap: "4px", fontSize: "0.82rem" }}>
                  <input type="checkbox" checked={rememberBuyer} onChange={(e) => setRememberBuyer(e.target.checked)} />
                  Remember
                </label>
              </span>
            )}
            <button type="button" className="btn btn--sm btn--ghost" onClick={() => void clearLinkedCustomer()}>Unlink</button>
          </div>
        )}

        {pendingApproval && (
          <div className="billing__capture" role="region" aria-label="Owner WhatsApp approval">
            <b>Owner Approval Needed · {pendingApproval.customerName} ({money(pendingApproval.amount)})</b>
            {pendingApproval.status === "needed" && (
              <button type="button" className="btn btn--sm btn--primary" onClick={() => void requestOwnerApproval()}>
                Send WhatsApp Yes/No Request to Owner
              </button>
            )}
            {pendingApproval.status === "pending" && (
              <button type="button" className="btn btn--sm btn--primary" onClick={() => void checkApprovalAndSettle()}>
                Check Owner Reply &amp; Settle
              </button>
            )}
            <button type="button" className="btn btn--sm btn--ghost" onClick={() => { setPendingApproval(null); selectPayment("paid"); }}>
              Switch to Paid
            </button>
          </div>
        )}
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
            <thead><tr><th>#</th><th>Product</th><th>Batch</th><th>Exp</th><th>Pack</th><th className="ta-right">MRP</th><th className="ta-center">Qty</th><th className="ta-right">Disc</th><th className="ta-right">Amount</th></tr></thead>
            <tbody>
              {(sale?.lines ?? []).map((line, index) => {
                const batch = batches[line.lineId];
                const heldOptions = medBatches[line.medId] ?? [];
                const selectedHeld = heldOptions.find((b) => b.batchId === line.batchId);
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
                  <td className="mono">
                    {heldOptions.length > 1 ? (
                      <div className="billing__batchcell" onClick={(event) => event.stopPropagation()}>
                        <select
                          className="billing__batchselect"
                          aria-label={`Batch for ${line.medName}`}
                          value={line.batchId ?? ""}
                          onChange={(event) => void mutateLine("sale.selectBatch", { lineId: line.lineId, batchId: event.target.value })}
                        >
                          {heldOptions.map((option) => (
                            <option key={option.batchId} value={option.batchId}>
                              {option.batchNo}{option.provisional ? " · unverified" : ""}
                            </option>
                          ))}
                        </select>
                        {selectedHeld?.provisional && <em className="billing__batchtag" title="From an unverified bill — flagged in Receiving">unverified</em>}
                      </div>
                    ) : (
                      <span className="billing__batchsingle">
                        {batch?.batchNo ?? line.batchId ?? "—"}
                        {selectedHeld?.provisional && <em className="billing__batchtag" title="From an unverified bill — flagged in Receiving"> · unverified</em>}
                      </span>
                    )}
                  </td>
                  <td className={expiresSoon(batch?.exp) ? "billing__expsoon" : undefined} title={expiresSoon(batch?.exp) ? `Expires within ${EXPIRY_WARN_MONTHS} months` : undefined}>{fmtExp(batch?.exp)}</td>
                  <td>{line.packSize > 1
                    ? <>strip / {line.packSize}{line.saleUnit === "strip" && <small className="billing__tabsnote" title={`${line.displayQty} strips of ${line.packSize} tablets`}> = {line.qty} tabs</small>}</>
                    : "unit"}</td>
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
                      onKeyDown={(event) => { if (event.key === "Enter") { event.currentTarget.blur(); searchInput.current?.focus(); } }}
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
              <tr className="billing__searchrow">
                <td className="ta-center">{(sale?.lines.length ?? 0) + 1}</td>
                <td colSpan={8}>
                  <div className="billing__searchcell" ref={searchArea}>
                    {searchLine}
                    {resultsList}
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <div className="billing__details" data-panel={detailPanel}>
        <div className="billing__paneltabs" role="tablist" aria-label="Counter details">
          {(["totals", "product"] as const).map((panel, index, panels) => (
            <button key={panel} role="tab" aria-selected={detailPanel === panel} tabIndex={detailPanel === panel ? 0 : -1}
              onClick={() => setDetailPanel(panel)} onKeyDown={(event) => {
                const next = event.key === "ArrowRight" ? (index + 1) % panels.length
                  : event.key === "ArrowLeft" ? (index + panels.length - 1) % panels.length
                  : event.key === "Home" ? 0 : event.key === "End" ? panels.length - 1 : null;
                if (next === null) return;
                event.preventDefault();
                setDetailPanel(panels[next]);
                (event.currentTarget.parentElement?.children[next] as HTMLButtonElement)?.focus();
              }}>{panel === "totals" ? "Totals" : "Product"}</button>
          ))}
        </div>
        <div className="billing__panels billing__panels--cam">

        <section className="billing__panel billing__productpanel">
          <header>Medicine <span>{selectedLine ? selectedLine.medName : "None"}</span></header>
          <div className="billing__productgrid">
            <div><small>Salt</small><b>{selectedLine ? productMeta : "—"}</b></div>
            <div className="billing__purchase-cost" title={purchaseTitle}><small>Purchase rate</small><b>{purchaseKnown && selectedBatch ? money(selectedBatch.purchaseRate) : "—"}</b></div>
            <div><small>Schedule</small><b>{selectedProduct?.schedule?.toUpperCase() || "—"}</b></div>
            <div><small>Distributor</small><b>{(selectedBatchId && distributors[selectedBatchId]) || "—"}</b></div>
            <div><small>Packaging</small><b>{selectedLine ? selectedLine.packSize > 1
              ? `${selectedLine.packSize} tabs/strip${selectedProduct?.stripsPerBox ? ` · ${selectedProduct.stripsPerBox} strips/box` : ""}`
              : selectedProduct?.form || "unit" : "—"}</b></div>
            <div className={expiresSoon(selectedBatch?.exp) ? "billing__expsoon" : undefined} title={expiresSoon(selectedBatch?.exp) ? `Expires within ${EXPIRY_WARN_MONTHS} months` : undefined}><small>Exp date</small><b>{fmtExp(selectedBatch?.exp)}</b></div>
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
          <div className="billing__settle" aria-label="Payment type"><button className={paymentChoice === "paid" ? "is-selected" : ""} aria-pressed={paymentChoice === "paid"} title="Mark as Paid (F6)" onClick={() => selectPayment("paid")}>Paid</button><button className={paymentChoice === "udhar" ? "is-selected" : ""} aria-pressed={paymentChoice === "udhar"} title="Put on Udhaar (F8)" onClick={() => selectPayment("udhar")}>Udhaar</button></div>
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

      {recallOpen && (
        <div className="rx-modal-backdrop" onClick={(e) => { if (e.target === e.currentTarget) setRecallOpen(false); }}>
          <section
            className="rx-modal"
            role="dialog"
            aria-modal="true"
            aria-label="Family and past medicines"
            onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setRecallOpen(false); } }}
          >
            <header className="rx-modal__head">
              <h3>Family / Past Meds{linkedCustomer && recallMode === "details" ? ` · ${linkedCustomer.name}` : ""}</h3>
              <button type="button" className="btn btn--sm btn--ghost" onClick={() => setRecallOpen(false)}>Close</button>
            </header>

            {recallMode === "details" && linkedCustomer ? (
              <div style={{ display: "grid", gap: "0.75rem" }}>
                <div className="pane" style={{ padding: "0.75rem", display: "grid", gap: "0.5rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <b style={{ fontSize: "1rem" }}>{linkedCustomer.name}</b>
                    <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                      <button
                        type="button"
                        className="btn btn--sm btn--primary"
                        onClick={() => void openFamilyDetailsModal(linkedCustomer.customerId)}
                      >
                        Family Details
                      </button>
                      <button
                        type="button"
                        className="btn btn--sm"
                        onClick={() => { setRecallMode("existing"); setCustQuery(""); setCustHits([]); }}
                      >
                        Switch Customer
                      </button>
                      <button
                        type="button"
                        className="btn btn--sm btn--ghost"
                        onClick={() => { setRecallMode("new"); }}
                      >
                        + New Customer
                      </button>
                    </div>
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "0.5rem", fontSize: "0.86rem", alignItems: "center" }}>
                    <div><span className="muted">Phone:</span> <b>{linkedCustomer.phone || "—"}</b></div>
                    <div><span className="muted">Building:</span> <b>{linkedCustomer.buildingName || (linkedCustomer.address ? linkedCustomer.address.split(",")[0] : "—")}</b></div>
                    <label style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
                      <span className="muted">Doctor:</span>
                      <input
                        type="text"
                        list="rx-counter-doctors"
                        aria-label="Customer doctor"
                        style={{ flex: 1, minWidth: "120px", padding: "2px 6px", fontSize: "0.85rem", fontWeight: 650 }}
                        placeholder="Type doctor name..."
                        value={doctorDraft}
                        onChange={(e) => setDoctorDraft(e.target.value)}
                        onBlur={(e) => void saveCustomerDoctor(e.target.value)}
                        onKeyDown={(e) => { if (e.key === "Enter") { e.currentTarget.blur(); } }}
                      />
                    </label>
                  </div>
                </div>

                {recallHistoryLoaded && recallHits.length === 0 && !recallQuery.trim() ? (
                  <div className="muted" style={{ fontSize: "0.9rem" }}>
                    No previous purchase history for {linkedCustomer.name}.
                  </div>
                ) : (
                  <>
                    <input
                      className="cmp__filter"
                      placeholder={`Search ${linkedCustomer.name}'s past medicines (name, salt, clue)...`}
                      value={recallQuery}
                      onChange={(e) => void loadCustomerHistory(linkedCustomer.customerId, e.target.value)}
                    />
                    {recallHits.length > 0 ? (
                      <table className="tbl" style={{ marginTop: 0 }}>
                        <thead>
                          <tr><th>Category</th><th>Medicine Name</th><th>Salt</th><th className="ta-right">MRP</th><th className="ta-right">Action</th></tr>
                        </thead>
                        <tbody>
                          {recallHits.slice(0, 15).map((h) => (
                            <tr key={`${h.saleId}-${h.lineId || h.medId}`}>
                              <td>{h.category || "General"}</td>
                              <td>
                                <b>{h.brand}</b>{h.strength ? ` ${h.strength}` : ""}
                                {(h.patientName || h.patientRelation) && (
                                  <div className="muted" style={{ fontSize: "0.78rem" }}>
                                    For: {h.patientName || h.buyerName}{h.patientRelation ? ` (${h.patientRelation})` : ""}
                                  </div>
                                )}
                              </td>
                              <td>{h.molecule || "—"}</td>
                              <td className="ta-right">{h.mrp ? money(h.mrp) : "—"}</td>
                              <td className="ta-right">
                                {h.inStock ? (
                                  <button
                                    type="button"
                                    className="btn btn--sm btn--primary"
                                    onClick={() => {
                                      void addMedicine({
                                        productId: h.medId, brand: h.brand, molecule: h.molecule, strength: h.strength,
                                        form: h.form, schedule: "otc", packSize: h.packSize, inStock: h.inStock, bestBatch: null,
                                      });
                                      setRecallOpen(false);
                                    }}
                                  >
                                    + Add
                                  </button>
                                ) : (
                                  <span className="muted" style={{ fontSize: "0.8rem" }}>Out of stock</span>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <span className="muted">No matching medicines in {linkedCustomer.name}&apos;s history.</span>
                    )}
                  </>
                )}
              </div>
            ) : recallMode === "new" ? (
              <div style={{ display: "grid", gap: "0.65rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <b>New Customer</b>
                  <button type="button" className="btn btn--sm btn--ghost" onClick={() => setRecallMode("existing")}>
                    Select Existing Customer
                  </button>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "0.55rem" }}>
                  <label style={{ display: "grid", gap: "3px", fontSize: "0.85rem" }}>
                    Customer Name *
                    <input
                      autoFocus
                      className="cmp__filter"
                      placeholder="Full name"
                      value={newCustForm.name}
                      onChange={(e) => setNewCustForm({ ...newCustForm, name: e.target.value })}
                    />
                  </label>
                  <label style={{ display: "grid", gap: "3px", fontSize: "0.85rem" }}>
                    Phone Number
                    <input
                      className="cmp__filter"
                      placeholder="10-digit mobile"
                      value={newCustForm.phone}
                      onChange={(e) => setNewCustForm({ ...newCustForm, phone: e.target.value })}
                    />
                  </label>
                  <label style={{ display: "grid", gap: "3px", fontSize: "0.85rem" }}>
                    Building Name (optional)
                    <input
                      className="cmp__filter"
                      placeholder="Building / Society name only"
                      value={newCustForm.buildingName}
                      onChange={(e) => setNewCustForm({ ...newCustForm, buildingName: e.target.value })}
                    />
                  </label>
                  <label style={{ display: "grid", gap: "3px", fontSize: "0.85rem" }}>
                    Doctor
                    <input
                      type="text"
                      list="rx-counter-doctors"
                      className="cmp__filter"
                      placeholder="Type doctor name (optional)"
                      value={newCustForm.doctorName}
                      onChange={(e) => setNewCustForm({ ...newCustForm, doctorName: e.target.value })}
                    />
                  </label>
                </div>
                <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
                  <button type="button" className="btn btn--ghost" onClick={() => setRecallMode("existing")}>Cancel</button>
                  <button type="button" className="btn btn--primary" onClick={() => void createNewCustomerFromRecall()}>
                    Save &amp; Select Customer
                  </button>
                </div>
              </div>
            ) : (
              <div style={{ display: "grid", gap: "0.7rem" }}>
                <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
                  <input
                    autoFocus
                    className="cmp__filter"
                    style={{ flex: 1, minWidth: "220px" }}
                    placeholder="Type existing customer name or phone..."
                    value={custQuery}
                    onChange={(e) => void searchCustomers(e.target.value)}
                  />
                  <button type="button" className="btn btn--sm btn--primary" onClick={() => setRecallMode("new")}>
                    + New Customer
                  </button>
                </div>
                {!custQuery.trim() ? (
                  <div className="muted" style={{ fontSize: "0.88rem" }}>
                    Start typing a customer name or phone to match an existing customer, or choose <b>+ New Customer</b>.
                  </div>
                ) : custHits.length > 0 ? (
                  <table className="tbl" style={{ marginTop: 0 }}>
                    <thead>
                      <tr><th>Customer Name</th><th>Phone</th><th>Building</th><th>Doctor</th><th /></tr>
                    </thead>
                    <tbody>
                      {custHits.map((hit) => (
                        <tr key={`${hit.customerId}-${hit.matchedMember?.memberId ?? "self"}`}>
                          <td>
                            <b>{hit.name}</b>
                            {hit.matchedMember && (
                              <div className="muted" style={{ fontSize: "0.78rem" }}>
                                Matched: {hit.matchedMember.name} ({hit.matchedMember.relation})
                              </div>
                            )}
                          </td>
                          <td>{hit.phone || "—"}</td>
                          <td>{hit.buildingName || (hit.address ? hit.address.split(",")[0] : "—")}</td>
                          <td>{hit.doctorName || "—"}</td>
                          <td className="ta-right">
                            <button
                              type="button"
                              className="btn btn--sm btn--primary"
                              onClick={() => void selectExistingInRecall(hit)}
                            >
                              Select
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
                    <span className="muted">No existing customer matches &ldquo;{custQuery}&rdquo;.</span>
                    <button
                      type="button"
                      className="btn btn--sm btn--primary"
                      onClick={() => {
                        setNewCustForm({ ...newCustForm, name: custQuery.trim() });
                        setRecallMode("new");
                      }}
                    >
                      + Create &ldquo;{custQuery.trim()}&rdquo;
                    </button>
                  </div>
                )}
              </div>
            )}
            <datalist id="rx-counter-doctors">
              {doctors.map((d) => <option key={d.doctorId} value={d.name} />)}
            </datalist>
          </section>
        </div>
      )}

      {familyModalOpen && familyDetails && (
        <div className="rx-modal-backdrop" onClick={(e) => { if (e.target === e.currentTarget) setFamilyModalOpen(false); }}>
          <section
            className="rx-modal"
            role="dialog"
            aria-modal="true"
            aria-label="Family details"
            onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setFamilyModalOpen(false); } }}
          >
            <header className="rx-modal__head">
              <h3>Family Details · {familyDetails.customerName}</h3>
              <button type="button" className="btn btn--sm btn--ghost" onClick={() => setFamilyModalOpen(false)}>Close</button>
            </header>

            <table className="tbl" style={{ marginTop: 0 }}>
              <thead>
                <tr><th>Name</th><th>Relationship</th><th className="ta-right">Udhaar</th></tr>
              </thead>
              <tbody>
                {familyDetails.members.map((m) => {
                  const active = selectedFamilyMember?.memberId === m.memberId && selectedFamilyMember?.name === m.name;
                  return (
                    <tr
                      key={`${m.memberId}-${m.name}`}
                      style={{ cursor: "pointer", background: active ? "var(--brand-weak)" : undefined }}
                      onClick={() => void selectFamilyMemberRow(m)}
                    >
                      <td><b>{m.name}</b></td>
                      <td>{m.relation}</td>
                      <td className={"ta-right" + (m.udhaar > 0 ? " bad" : "")}>
                        <b>{m.udhaar > 0 ? money(m.udhaar) : "0"}</b>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            {selectedFamilyMember && (
              <div style={{ display: "grid", gap: "0.45rem", borderTop: "1px solid var(--line)", paddingTop: "0.6rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <b>Medicines purchased · {selectedFamilyMember.name} ({selectedFamilyMember.relation})</b>
                  <span className="muted" style={{ fontSize: "0.82rem" }}>
                    {memberMedsLoading ? "Loading..." : `${memberMeds.length} item${memberMeds.length === 1 ? "" : "s"}`}
                  </span>
                </div>
                {!memberMedsLoading && memberMeds.length === 0 ? (
                  <span className="muted">No medicines purchased under {selectedFamilyMember.name} yet.</span>
                ) : memberMeds.length > 0 ? (
                  <table className="tbl" style={{ marginTop: 0 }}>
                    <thead>
                      <tr><th>Category</th><th>Medicine Name</th><th>Salt</th><th className="ta-right">MRP</th><th /></tr>
                    </thead>
                    <tbody>
                      {memberMeds.map((h) => (
                        <tr key={`${h.saleId}-${h.lineId || h.medId}`}>
                          <td>{h.category || "General"}</td>
                          <td><b>{h.brand}</b>{h.strength ? ` ${h.strength}` : ""}</td>
                          <td>{h.molecule || "—"}</td>
                          <td className="ta-right">{h.mrp ? money(h.mrp) : "—"}</td>
                          <td className="ta-right">
                            {h.inStock ? (
                              <button
                                type="button"
                                className="btn btn--sm btn--primary"
                                onClick={() => {
                                  void addMedicine({
                                    productId: h.medId, brand: h.brand, molecule: h.molecule, strength: h.strength,
                                    form: h.form, schedule: "otc", packSize: h.packSize, inStock: h.inStock, bestBatch: null,
                                  });
                                  setFamilyModalOpen(false);
                                  setRecallOpen(false);
                                }}
                              >
                                + Add to bill
                              </button>
                            ) : (
                              <span className="muted" style={{ fontSize: "0.8rem" }}>Out of stock</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : null}
              </div>
            )}
          </section>
        </div>
      )}

      {shortfallRequest && (
        <div className="rx-modal-backdrop" onClick={(e) => { if (e.target === e.currentTarget) setShortfallRequest(null); }}>
          <section
            className="rx-modal"
            style={{ maxWidth: "480px" }}
            role="dialog"
            aria-modal="true"
            aria-label="Shortfall medicine request"
            onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setShortfallRequest(null); searchInput.current?.focus(); } }}
          >
            <header className="rx-modal__head">
              <h3>Shortfall &rarr; Customer Request</h3>
              <button type="button" className="btn btn--sm btn--ghost" onClick={() => setShortfallRequest(null)}>Close</button>
            </header>
            <div style={{ fontSize: "0.92rem", lineHeight: 1.45 }}>
              <b>{shortfallRequest.medName}</b>
              <div className="muted" style={{ marginTop: "4px" }}>
                Wanted: <b>{shortfallRequest.desiredDisplay} {shortfallRequest.unit}{shortfallRequest.desiredDisplay === 1 ? "" : "s"}</b>
                {" · "}
                Available &amp; kept on bill: <b>{shortfallRequest.soldDisplay} {shortfallRequest.soldUnit}{shortfallRequest.soldDisplay === 1 ? "" : "s"}</b>
                {" · "}
                Requesting: <b className="bad">{shortfallRequest.shortfallDisplay} {shortfallRequest.unit}{shortfallRequest.shortfallDisplay === 1 ? "" : "s"}</b>
              </div>
            </div>
            <label style={{ display: "grid", gap: "4px", fontSize: "0.86rem", fontWeight: 650 }}>
              Customer / Counter name
              <input
                autoFocus
                className="cmp__filter"
                value={shortfallRequest.customerName}
                onChange={(e) => setShortfallRequest((cur) => cur ? { ...cur, customerName: e.target.value } : null)}
                onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void confirmShortfallRequest(); } }}
                placeholder="Customer name or Counter label"
              />
            </label>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button
                type="button"
                className="btn btn--sm"
                onClick={() => { setShortfallRequest(null); searchInput.current?.focus(); }}
              >
                Skip (Sell {shortfallRequest.soldDisplay} only)
              </button>
              <button
                type="button"
                className="btn btn--sm btn--primary"
                disabled={savingShortfallReq}
                onClick={() => void confirmShortfallRequest()}
              >
                {savingShortfallReq ? "Saving..." : `Place Request (${shortfallRequest.shortfallDisplay})`}
              </button>
            </div>
          </section>
        </div>
      )}

      {quickReqOpen && (() => {
        const reqTotal = reqItems.reduce((sum, it) => sum + reqLineAmount(it), 0);
        return (
        <div className="rx-modal-backdrop" onClick={(e) => { if (e.target === e.currentTarget) setQuickReqOpen(false); }}>
          <section
            className="rx-modal"
            role="dialog"
            aria-modal="true"
            aria-label="Customer medicine request"
            onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setQuickReqOpen(false); } }}
          >
            <header className="rx-modal__head">
              <h3>Customer Request</h3>
              <button type="button" className="btn btn--sm btn--ghost" onClick={() => setQuickReqOpen(false)}>Close</button>
            </header>

            <div style={{ position: "relative" }}>
              <label style={{ display: "grid", gap: "4px", fontSize: "0.86rem" }}>
                Customer Full Name
                <input
                  autoFocus
                  className="cmp__filter"
                  placeholder="Type customer full name..."
                  value={reqCustQuery}
                  onChange={(e) => void onReqCustomerInput(e.target.value)}
                />
              </label>
              {reqCustHits.length > 0 && (
                <div className="billing__custdrop" style={{ width: "100%" }}>
                  {reqCustHits.slice(0, 8).map((hit) => (
                    <button key={`${hit.customerId}-${hit.matchedMember?.memberId ?? "self"}`} type="button" onClick={() => void selectReqCustomer(hit)}>
                      <span><b>{hit.name}</b>{hit.phone ? <small className="muted"> · {hit.phone}</small> : null}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {reqPastMeds.length > 0 && (
              <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap", fontSize: "0.84rem" }}>
                <span className="muted">Past Medicines:</span>
                {reqPastMeds.slice(0, 5).map((pm) => (
                  <button
                    key={`${pm.saleId}-${pm.brand}`}
                    type="button"
                    className="btn btn--sm"
                    onClick={() => addReqLine({ medId: pm.medId, medName: pm.brand, packSize: pm.packSize, form: pm.form, mrp: pm.mrp })}
                  >
                    + {pm.brand}
                  </button>
                ))}
              </div>
            )}

            <div style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: "8px", alignItems: "end" }}>
              <div style={{ position: "relative" }}>
                <label style={{ display: "grid", gap: "4px", fontSize: "0.86rem" }}>
                  Medicine / Salt
                  <input
                    className="cmp__filter"
                    placeholder="Type brand or salt..."
                    value={quickReqMed}
                    onChange={(e) => void onReqMedSearch(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && quickReqMed.trim()) {
                        e.preventDefault();
                        if (reqMedMatches.length > 0) {
                          const m = reqMedMatches[0];
                          addReqLine({ medId: m.productId, medName: m.brand, packSize: m.packSize, form: m.form, mrp: m.bestBatch?.mrp ?? m.lastMrp ?? 0 });
                        } else {
                          addReqLine({ medId: "", medName: quickReqMed.trim(), packSize: 1, mrp: 0 });
                        }
                      }
                    }}
                  />
                </label>
                {reqMedMatches.length > 0 && (
                  <div className="billing__custdrop" style={{ width: "100%" }}>
                    {reqMedMatches.map((m) => {
                      const knownMrp = m.bestBatch?.mrp ?? m.lastMrp ?? 0;
                      return (
                        <button
                          key={m.productId}
                          type="button"
                          onClick={() => addReqLine({ medId: m.productId, medName: m.brand, packSize: m.packSize, form: m.form, mrp: knownMrp })}
                        >
                          <span>
                            <b>{m.brand}</b> <small className="muted">{m.molecule} {m.strength}</small>
                          </span>
                          <span>
                            {knownMrp > 0 ? <small className="muted" style={{ marginRight: "6px" }}>MRP {money(knownMrp)}</small> : null}
                            <span className={m.inStock ? "ok" : "muted"}>{m.inStock ? "On rack" : "Out of stock"}</span>
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
              <button
                type="button"
                className="btn btn--sm btn--primary"
                disabled={!quickReqMed.trim()}
                onClick={() => {
                  const m = reqMedMatches.find((x) => x.brand.toLowerCase() === quickReqMed.trim().toLowerCase()) ?? reqMedMatches[0];
                  if (m) addReqLine({ medId: m.productId, medName: m.brand, packSize: m.packSize, form: m.form, mrp: m.bestBatch?.mrp ?? m.lastMrp ?? 0 });
                  else addReqLine({ medId: "", medName: quickReqMed.trim(), packSize: 1, mrp: 0 });
                }}
              >
                + Add
              </button>
            </div>

            {reqItems.length > 0 && (
              <table className="tbl" style={{ marginTop: 0 }}>
                <thead>
                  <tr><th>Medicine Name</th><th>Qty</th><th className="ta-right">MRP</th><th className="ta-right">Amount</th><th /></tr>
                </thead>
                <tbody>
                  {reqItems.map((it, idx) => (
                    <tr key={`${it.medName}-${idx}`}>
                      <td><b>{it.medName}</b></td>
                      <td>
                        <div style={{ display: "inline-flex", gap: "4px", alignItems: "center" }}>
                          <input
                            type="number"
                            min={1}
                            aria-label={`Quantity for ${it.medName}`}
                            style={{ width: "4rem", padding: "2px 6px" }}
                            value={it.qty}
                            onChange={(e) => {
                              const nextQty = Math.max(1, Math.round(Number(e.target.value) || 1));
                              setReqItems((cur) => cur.map((x, i) => i === idx ? { ...x, qty: nextQty } : x));
                            }}
                          />
                          {it.packSize > 1 ? (
                            <select
                              aria-label={`Unit for ${it.medName}`}
                              value={it.unit}
                              onChange={(e) => {
                                const nextUnit = e.target.value as "strip" | "tab";
                                setReqItems((cur) => cur.map((x, i) => i === idx ? { ...x, unit: nextUnit } : x));
                              }}
                            >
                              <option value="strip">Strip</option>
                              <option value="tab">Tab</option>
                            </select>
                          ) : (
                            <span className="muted" style={{ fontSize: "0.82rem" }}>unit</span>
                          )}
                        </div>
                      </td>
                      <td className="ta-right">{it.mrp > 0 ? money(it.mrp) : "—"}</td>
                      <td className="ta-right"><b>{it.mrp > 0 ? money(reqLineAmount(it)) : "—"}</b></td>
                      <td className="ta-right">
                        <button type="button" className="btn btn--sm btn--ghost" onClick={() => setReqItems((cur) => cur.filter((_, i) => i !== idx))}>Remove</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <td colSpan={3} className="ta-right"><b>Total</b></td>
                    <td className="ta-right"><b>{money(reqTotal)}</b></td>
                    <td />
                  </tr>
                </tfoot>
              </table>
            )}

            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", flexWrap: "wrap" }}>
              <label style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "0.88rem" }}>
                <input
                  type="checkbox"
                  checked={reqUpfrontPaid}
                  onChange={(e) => {
                    const checked = e.target.checked;
                    setReqUpfrontPaid(checked);
                    if (checked && !reqPaidRupees && reqTotal > 0) setReqPaidRupees((reqTotal / 100).toFixed(2));
                  }}
                />
                <span>Customer paid upfront (advance)</span>
              </label>
              {reqUpfrontPaid && (
                <label style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "0.86rem" }}>
                  <span>Paid ₹</span>
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    style={{ width: "6.5rem", padding: "4px 6px" }}
                    value={reqPaidRupees || (reqTotal > 0 ? (reqTotal / 100).toFixed(2) : "")}
                    onChange={(e) => setReqPaidRupees(e.target.value)}
                  />
                </label>
              )}
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "8px" }}>
              <button type="button" className="btn btn--ghost" onClick={() => setQuickReqOpen(false)}>Cancel</button>
              <button type="button" className="btn btn--primary" onClick={() => void submitQuickRequest()}>
                Save Request{reqItems.length > 0 ? ` (${reqItems.length + (quickReqMed.trim() ? 1 : 0)})` : ""}
              </button>
            </div>
          </section>
        </div>
        );
      })()}
    </div>
  );
}