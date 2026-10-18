// The ONLY channel to the backend (FastAPI on 127.0.0.1). No business logic here —
// the UI sends frozen command/query envelopes and renders the DTOs it gets back.
import type { PaperMode, RenderedBill, ShopSettings } from "./printing";
import type { MatLayout, MatView, StationMode, StationResult, StationState } from "./types";

export type CommandEnvelope = {
  name: string;
  payload?: Record<string, unknown>;
  correlation: string;
  causation?: string;
  actor?: string;
  device?: string;
};

export type CommandResult = {
  ok: boolean;
  correlation: string;
  events: string[];
  result: Record<string, unknown>;
  replayed: boolean;
};

export type QueryEnvelope = {
  name: string;
  params?: Record<string, unknown>;
  actor?: string;
};

export type QueryResult<T = unknown> = {
  data: T;
  asOfHlc: string | null;
};

export type Rejection = { ok: false; code: string; rule: string; message: string };

declare global {
  interface Window {
    RXPHARMA_API?: string;
  }
}

function baseUrl(): string {
  // Electron's preload injects the resolved backend URL; the browser dev server
  // falls back to the default localhost port.
  return window.RXPHARMA_API ?? "http://127.0.0.1:8765";
}

export function newCorrelation(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(baseUrl() + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const parsed = await res.json();
  if (!res.ok) {
    throw parsed as Rejection;
  }
  return parsed as T;
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(baseUrl() + path);
  const parsed = await res.json();
  if (!res.ok) throw parsed as Rejection;
  return parsed as T;
}

async function put<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(baseUrl() + path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const parsed = await res.json();
  if (!res.ok) throw parsed as Rejection;
  return parsed as T;
}

// ---- Phones and other devices on the shop network --------------------------

export type NetworkStatus = {
  enabled: boolean;
  running: boolean;
  port: number;
  hosts: string[];
  serverName: string;
  certSha256: string | null;
  announcing: boolean;
  firewall: "present" | "missing" | "unknown";
};

export type PairedDevice = {
  deviceId: string;
  name: string;
  kind: "phone" | "pc";
  owner: string;
  scope: "scanner" | "station";
  pairedAt: string;
  lastSeenAt: string;
  revoked: boolean;
  revokedAt: string;
};

export const networkStatus = () => get<NetworkStatus>("/network");
export const setNetwork = (enabled: boolean) => post<NetworkStatus>("/network", { enabled });
export const fixFirewall = () => post<{ prompted: boolean; message: string }>("/network/firewall", {});
export const startPairing = (kind: "phone" | "pc" = "phone", station = "main") =>
  post<{ code: string; expiresIn: number; qr: string }>("/devices/pairing", { kind, station });
export const listDevices = () => get<PairedDevice[]>("/devices");
export const revokeDevice = (deviceId: string) =>
  post<{ ok: boolean; revoked: boolean }>(`/devices/${encodeURIComponent(deviceId)}/revoke`, {});

// ---- Phone scanner stations --------------------------------------------------

export type StationStatePatch = { mode: StationMode; name?: string; saleId?: string; receiptId?: string };

const stationPath = (station: string) => `/station/${encodeURIComponent(station)}`;

export const putStationState = (station: string, state: StationStatePatch) =>
  put<{ ok: boolean; state: StationState }>(`${stationPath(station)}/state`, state);
export const getStationResults = (station: string, after = 0) =>
  get<{ latest: number; results: StationResult[] }>(`${stationPath(station)}/results?after=${after}`);
export const ackStationResults = (station: string, upTo: number) =>
  post<{ ok: boolean }>(`${stationPath(station)}/ack`, { upTo });
export const getStations = () => get<StationState[]>("/stations");
export const matLayouts = () => get<MatLayout[]>("/station/mat-layouts");
export const getMat = (matId: string) => get<MatView>(`/station/mat/${encodeURIComponent(matId)}`);
export const matLayoutPdfUrl = (name: string) => `${baseUrl()}/station/mat-layouts/${encodeURIComponent(name)}.pdf`;

// ---- Live change notices ----------------------------------------------------

export type ChangeNotice = { seq: number; aggregate: string; id: string; type: string; device: string } & Record<string, unknown>;

/** Follow live change notices for some topics ("receipt:<id>", "device", ...).
 *  The browser reconnects by itself and resumes from the last notice it saw;
 *  `onReset` means it was away too long and should reload what it shows. */
export function subscribeChanges(topics: string[], onChanges: (batch: ChangeNotice[]) => void, onReset?: () => void): () => void {
  if (typeof EventSource === "undefined") return () => {};
  const source = new EventSource(`${baseUrl()}/events?topics=${encodeURIComponent(topics.join(","))}`);
  source.addEventListener("changes", (event) => {
    try { onChanges(JSON.parse((event as MessageEvent).data) as ChangeNotice[]); } catch { /* a garbled message is skipped */ }
  });
  source.addEventListener("reset", () => onReset?.());
  return () => source.close();
}

export const STATION_POLL_MS = 3000;

/** What a station subscriber is told: a live notice (`StateChanged`, `ScanResult`,
 *  `MatProgress`), or `Poll`/`Reset` when it should simply look again. */
export type StationNotice = { type: string } & Partial<Omit<ChangeNotice, "type">>;

/** Follow one station: live notices on `station:<id>`, plus a poll every 3 s so
 *  results still arrive when the live channel is unavailable. */
export function subscribeStation(stationId: string, onNotice: (notice: StationNotice) => void): () => void {
  const stop = subscribeChanges([`station:${stationId}`],
    (batch) => batch.forEach((notice) => onNotice(notice)), () => onNotice({ type: "Reset" }));
  const timer = setInterval(() => onNotice({ type: "Poll" }), STATION_POLL_MS);
  return () => { clearInterval(timer); stop(); };
}

export function sendCommand(cmd: CommandEnvelope): Promise<CommandResult> {
  return post<CommandResult>("/command", cmd);
}

export function runQuery<T = unknown>(q: QueryEnvelope): Promise<QueryResult<T>> {
  return post<QueryResult<T>>("/query", q);
}

export function printPreview(body: { settings: ShopSettings; mode: PaperMode; saleId?: string; guides: boolean }): Promise<RenderedBill> {
  return post("/printing/preview", body);
}

export async function printOutput(jobId: string): Promise<RenderedBill> {
  const response = await fetch(`${baseUrl()}/printing/output/${encodeURIComponent(jobId)}`);
  const result = await response.json();
  if (!response.ok) throw result;
  return result;
}

// Operational trigger for the mailbox sweep (the "Check inbox now" button). Runs
// the backend fetch service directly, off the command bus.
export function fetchMailbox(): Promise<{ fetched: number; seen?: number; skipped?: string; error?: string }> {
  return post("/mailbox/fetch", {});
}

// Take a bill that was read out of the mailbox into receiving, as a purchase
// invoice with an open goods receipt. Idempotent — pressing it twice re-opens
// the same receipt rather than importing the goods again.
export function bringInBill(fetchId: string): Promise<{ ok: boolean; reason?: string; invoiceId?: string; receiptId?: string; lines?: number }> {
  return post("/mailbox/bring-in/" + encodeURIComponent(fetchId), {});
}

// The columns of a spreadsheet or CSV bill and what each was taken for, so a person can confirm them.
export type ColumnsView = {
  ok: boolean;
  reason?: string;
  fingerprint?: string;
  saved?: boolean;                       // a confirmed mapping for this export format already exists
  columns?: { index: number; label: string; attr: string; guessed: boolean }[];
  sample?: string[][];
  kinds?: { attr: string; label: string }[];
};
export const mailboxColumns = (fetchId: string) => get<ColumnsView>("/mailbox/columns/" + encodeURIComponent(fetchId));
export const setMailboxColumns = (fetchId: string, headers: Record<string, string>, save: boolean) =>
  post<{ ok: boolean; lines?: number; reason?: string; message?: string }>(
    "/mailbox/columns/" + encodeURIComponent(fetchId), { headers, save });

// Read one photographed strip against the shelf batches of `medId`. The frame is
// sent as the raw body, not multipart, so the backend needs no upload dependency.
export async function readStrip(medId: string, frame: Blob): Promise<StripReadResult> {
  const response = await fetch(`${baseUrl()}/strip/read?medId=${encodeURIComponent(medId)}`, {
    method: "POST",
    headers: { "Content-Type": frame.type || "image/jpeg" },
    body: frame,
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.reason || result.message || "The strip reader could not be reached.");
  return result as StripReadResult;
}

export type ScanBatchOption = { batchId: string; batchNo: string; exp: string; qty: number; mrp: number; status?: string };
export type ManualScanVerification = { batchNo: string; expiry: string; patient?: string; prescriber?: string };

export type StripReadResult = {
  verdict: "confident" | "check" | "ambiguous" | "unmatched" | "read";
  reason: string;
  medId: string;
  medName: string;
  medScore?: number;
  medMatchedText?: string;
  medVerified?: boolean;
  medCandidates?: { productId: string; brand: string; score: number }[];
  batchOptions?: ScanBatchOption[];
  resolution?: "manual";
  manualVerification?: ManualScanVerification;
  batchId: string;
  batchNo: string;
  expiryAgrees: "yes" | "no" | "unknown";
  score: number;
  runnerUp: number;
  candidates: number;
  shelf?: string[];
  read?: { batch: string; exp: string; mfg: string; mrp: number; pack: string };
  rawText?: string;
  timings?: { ocrMs?: number; totalMs?: number; rotations?: number; angle?: number; width?: number; height?: number };
};

