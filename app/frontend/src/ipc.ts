// The ONLY channel to the backend (FastAPI on 127.0.0.1). No business logic here —
// the UI sends frozen command/query envelopes and renders the DTOs it gets back.
import type { PaperMode, RenderedBill, ShopSettings } from "./printing";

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

export const prescriptionPhotoUrl = (prescriptionId: string) => `${baseUrl()}/prescriptions/${encodeURIComponent(prescriptionId)}/photo`;

/** Tell paired phones which bill is open, so a prescription photo goes to it. Best effort. */
export async function reportStation(mode: "idle" | "counter", saleId = "", name = ""): Promise<void> {
  try {
    await fetch(`${baseUrl()}/station/main/state`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, saleId, name }),
    });
  } catch { /* phones then ask for a bill number */ }
}
export const listDevices = () => get<PairedDevice[]>("/devices");

/** Words a paired phone heard, waiting for this counter. */
export type PhoneWords = { utteranceId: string; text: string; lang: string; alternatives: string[]; device: string };

/** The oldest words a phone sent that nobody has taken yet, or null. Taken once. */
export const takePhoneWords = () => get<{ item: PhoneWords | null }>("/voice/next").then((r) => r.item);
export const revokeDevice = (deviceId: string) =>
  post<{ ok: boolean; revoked: boolean }>(`/devices/${encodeURIComponent(deviceId)}/revoke`, {});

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

export type ScanBatchOption = { batchId: string; batchNo: string; exp: string; qty: number; mrp: number; status?: string };

