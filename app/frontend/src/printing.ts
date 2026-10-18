import { newCorrelation, printOutput, printPreview, sendCommand } from "./ipc";

export type PaperMode = "preprinted" | "plain";
export type PharmacyDetails = {
  name: string; address: string; phone: string; email: string; drugLicence: string; gstin: string;
  taxScheme: "unconfigured" | "regular" | "composition" | "unregistered"; footer: string; logo: string;
};
export type PrintField = {
  key: string; label: string; x: number; y: number; width: number; height: number;
  fontSize: number; align: "left" | "center" | "right"; bold: boolean; visible: boolean; showLabel: boolean;
};
export type PrintColumn = { key: string; label: string; width: number; align: "left" | "center" | "right" };
export type PrintTable = { x: number; y: number; bottom: number; rowHeight: number; headerHeight: number;
  fontSize: number; showHeadings: boolean; columns: PrintColumn[] };
export type PrintLayout = { name: string; width: number; height: number; margin: number; offsetX: number; offsetY: number;
  printer: string; background: string; fields: PrintField[]; table: PrintTable };
export type ShopSettings = { version: number; pharmacy: PharmacyDetails;
  printing: { configured: boolean; plainPaperEnabled: boolean; defaultMode: PaperMode; preprinted: PrintLayout; plain: PrintLayout } };
export type SavedBillSummary = { saleId: string; billNo: string; issuedAt: string; customerName: string; total: number };
export type SavedBill = SavedBillSummary & { customerAddress: string; doctor: string; payment: string;
  pharmacy: PharmacyDetails; gross: number; discount: number; adjustment: number; total: number;
  lines: { name: string; batch: string; expiry: string; qty: number; unit: string; amount: number; pack: string }[] };
export type RenderedBill = { html: string; width: number; height: number; pages: number; printer: string };
export type PrinterChoice = { name: string; displayName: string; isDefault: boolean };
export type PrintResult = { status: "submitted" | "dialog_opened" | "cancelled" | "failed"; message: string };
export type PrintHistory = { jobId: string; at: string; mode: PaperMode; status: string; message: string };

declare global {
  interface Window {
    RXPHARMA_PRINTER?: {
      list: () => Promise<PrinterChoice[]>;
      print: (jobId: string) => Promise<PrintResult>;
      test: (settings: ShopSettings, mode: PaperMode) => Promise<PrintResult>;
    };
  }
}

export function printError(error: unknown): string {
  if (error instanceof Error) return error.message;
  if (error && typeof error === "object" && "message" in error) return String(error.message);
  return "Unable to prepare this bill. Check the print settings.";
}

export function layoutWarnings(layout: PrintLayout): string[] {
  const table = layout.table;
  const boxes = [
    { label: "Medicine table", x: table.x, y: table.y, width: table.columns.reduce((sum, column) => sum + column.width, 0), height: table.bottom - table.y },
    ...layout.fields.filter(field => field.visible).map(field => ({ ...field, label: field.label || field.key })),
  ];
  const warnings: string[] = [];
  for (const box of boxes) {
    if (box.x + layout.offsetX < layout.margin || box.y + layout.offsetY < layout.margin
        || box.x + layout.offsetX + box.width > layout.width - layout.margin
        || box.y + layout.offsetY + box.height > layout.height - layout.margin) warnings.push(`${box.label} is outside the paper margins.`);
  }
  boxes.forEach((first, index) => boxes.slice(index + 1).forEach(second => {
    if (Math.min(first.x + first.width, second.x + second.width) - Math.max(first.x, second.x) > 0.1
        && Math.min(first.y + first.height, second.y + second.height) - Math.max(first.y, second.y) > 0.1) warnings.push(`${first.label} overlaps ${second.label}.`);
  }));
  if (table.bottom - table.y < table.rowHeight + (table.showHeadings ? table.headerHeight : 0)) warnings.push("Leave room for at least one medicine row.");
  return warnings;
}

async function browserPrint(document: RenderedBill): Promise<PrintResult> {
  const frame = window.document.createElement("iframe");
  frame.title = "Bill printer";
  frame.style.cssText = "position:fixed;left:-10000px;top:0;width:1000px;height:1000px;border:0";
  frame.setAttribute("sandbox", "allow-modals allow-same-origin");
  return new Promise((resolve, reject) => {
    frame.onload = () => {
      try {
        const contents = frame.contentDocument;
        if (!contents || !frame.contentWindow) throw new Error("The print window is unavailable.");
        const clipped = [...contents.querySelectorAll(".field")].some(element => element.scrollHeight > element.clientHeight + 2 || element.scrollWidth > element.clientWidth + 2);
        if (clipped) throw new Error("Text does not fit this layout. Adjust its field or column size in Settings.");
        frame.contentWindow.addEventListener("afterprint", () => frame.remove(), { once: true });
        frame.contentWindow.focus();
        frame.contentWindow.print();
        resolve({ status: "dialog_opened", message: "Print dialog opened. Check the printer output." });
      } catch (error) { frame.remove(); reject(error); }
    };
    frame.onerror = () => { frame.remove(); reject(new Error("The print document could not be opened.")); };
    frame.srcdoc = document.html;
    window.document.body.appendChild(frame);
  });
}

export async function sendSavedBillToPrinter(saleId: string, mode: PaperMode, correlation: string): Promise<PrintResult> {
  const request = await sendCommand({ name: "printing.request", payload: { saleId, mode }, correlation });
  const jobId = String(request.result.jobId);
  const output = await printOutput(jobId);
  let outcome: PrintResult;
  try { outcome = window.RXPHARMA_PRINTER ? await window.RXPHARMA_PRINTER.print(jobId) : await browserPrint(output); }
  catch (error) { outcome = { status: "failed", message: printError(error) }; }
  try {
    await sendCommand({ name: "printing.report", correlation: newCorrelation(), payload: { jobId, ...outcome } });
  } catch {
    return { ...outcome, message: `${outcome.message} Print status could not be saved; check before retrying.` };
  }
  return outcome;
}

export async function sendTestToPrinter(settings: ShopSettings, mode: PaperMode): Promise<PrintResult> {
  if (window.RXPHARMA_PRINTER) return window.RXPHARMA_PRINTER.test(settings, mode);
  return browserPrint(await printPreview({ settings, mode, guides: false }));
}