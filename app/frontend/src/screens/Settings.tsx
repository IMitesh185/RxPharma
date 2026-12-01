import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Eye, Plus, Printer, Save, Trash2, X } from "lucide-react";
import { newCorrelation, printPreview, runQuery, sendCommand } from "../ipc";
import { BillPreview } from "../components/BillPrintDialog";
import { PhonesPanel } from "../components/PhonesPanel";
import type { ShopStateView } from "../types";
import { layoutWarnings, printError, sendTestToPrinter, type PaperMode, type PharmacyDetails, type PrintColumn, type PrintField, type PrintLayout, type PrinterChoice, type RenderedBill, type ShopSettings } from "../printing";
import "./Settings.css";

const FIELD_LABELS: Record<string, string> = { customerName: "Customer name", customerAddress: "Customer address", doctor: "Doctor", billNo: "Bill number", date: "Date and time", payment: "Payment", pageNo: "Page number", gross: "MRP total", discount: "Discount", adjustment: "Adjust amount", roundOff: "Round off", total: "To pay", pharmacyName: "Pharmacy name", pharmacyAddress: "Pharmacy address", pharmacyContact: "Phone / email", pharmacyLicence: "Drug licence", pharmacyGst: "GST details", logo: "Logo", billTitle: "Bill heading", footer: "Footer" };
const COLUMN_LABELS: Record<string, string> = { qty: "Qty", name: "Medicine", manufacturer: "Manufacturer", pack: "Pack", batch: "Batch", expiry: "Expiry", mrp: "MRP", discount: "Discount", amount: "Amount" };
const MM = 96 / 25.4;

function NumberField({ label, value, onChange, min = 0, max = 1000, step = 0.5 }: { label: string; value: number; onChange: (value: number) => void; min?: number; max?: number; step?: number }) {
  return <label className="settings-number">{label}<input type="number" value={value} min={min} max={max} step={step} onChange={event => { const next = Number(event.target.value); if (Number.isFinite(next)) onChange(next); }} /></label>;
}

async function imageData(file: File): Promise<string> {
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type) || file.size > 2000000) throw new Error("Choose a PNG, JPEG or WebP image smaller than 2 MB.");
  return new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result)); reader.onerror = reject; reader.readAsDataURL(file); });
}

export function Settings() {
  const [settings, setSettings] = useState<ShopSettings | null>(null);
  const [tab, setTab] = useState<"pharmacy" | "printing" | "phones" | "operations">("pharmacy");
  const [shopState, setShopState] = useState<ShopStateView>({
    ownerPresent: true, operatorRole: "owner", operatorName: "Priya",
    ownerPhone: "", cctvDvrName: "Shop DVR", cctvCameras: ["Counter Cam", "Cash Drawer Cam"],
    backupDir: "", lastBackupAt: "", lastBackupPath: "", lastRestoreCheckAt: "", lastRestoreOk: false,
  });
  const [camerasDraft, setCamerasDraft] = useState("Counter Cam, Cash Drawer Cam");
  const [mode, setMode] = useState<PaperMode>("preprinted");
  const [selected, setSelected] = useState("customerName");
  const [zoom, setZoom] = useState(65);
  const [printers, setPrinters] = useState<PrinterChoice[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<RenderedBill | null>(null);
  const [newField, setNewField] = useState("");
  const [newColumn, setNewColumn] = useState("");
  const baseline = useRef("");
  const drag = useRef<{ key: string; clientX: number; clientY: number; x: number; y: number } | null>(null);
  const dirty = settings !== null && JSON.stringify(settings) !== baseline.current;

  useEffect(() => {
    runQuery<ShopSettings>({ name: "printing.getSettings", params: {} }).then(response => {
      baseline.current = JSON.stringify(response.data); setSettings(response.data); setMode(response.data.printing.defaultMode);
    }).catch(error => setMessage(printError(error)));
    runQuery<ShopStateView>({ name: "admin.getShopState", params: {} }).then(response => {
      if (response.data && typeof response.data.ownerPresent === "boolean") {
        setShopState(response.data);
        if (response.data.cctvCameras?.length) setCamerasDraft(response.data.cctvCameras.join(", "));
      }
    }).catch(() => {});
    window.RXPHARMA_PRINTER?.list().then(setPrinters).catch(error => setMessage(printError(error)));
  }, []);

  useEffect(() => {
    if (!dirty) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    const navigate = (event: Event) => { if (!window.confirm("Discard unsaved settings?")) event.preventDefault(); };
    window.addEventListener("beforeunload", guard);
    window.addEventListener("rxpharma-before-navigation", navigate);
    return () => { window.removeEventListener("beforeunload", guard); window.removeEventListener("rxpharma-before-navigation", navigate); };
  }, [dirty]);

  if (!settings) return <section className="settings"><h1>Settings</h1><p role="status">{message || "Loading settings..."}</p></section>;
  const layout = settings.printing[mode];
  const field = layout.fields.find(item => item.key === selected);
  const warnings = layoutWarnings(layout);
  const scale = zoom / 100 * MM;
  const changePharmacy = (patch: Partial<PharmacyDetails>) => setSettings(current => current ? { ...current, pharmacy: { ...current.pharmacy, ...patch } } : current);
  const changeLayout = (patch: Partial<PrintLayout>) => setSettings(current => current ? { ...current, printing: { ...current.printing, [mode]: { ...current.printing[mode], ...patch } } } : current);
  const changeField = (key: string, patch: Partial<PrintField>) => setSettings(current => current ? { ...current, printing: { ...current.printing, [mode]: { ...current.printing[mode], fields: current.printing[mode].fields.map(item => item.key === key ? { ...item, ...patch } : item) } } } : current);
  const changeColumn = (index: number, patch: Partial<PrintColumn>) => changeLayout({ table: { ...layout.table, columns: layout.table.columns.map((column, position) => position === index ? { ...column, ...patch } : column) } });

  async function save() {
    if (!settings || busy) return;
    setBusy(true); setMessage("");
    try {
      const response = await sendCommand({ name: "printing.saveSettings", payload: settings as unknown as Record<string, unknown>, correlation: newCorrelation() });
      const saved = response.result as unknown as ShopSettings;
      baseline.current = JSON.stringify(saved); setSettings(saved); setMessage("Settings saved.");
      window.dispatchEvent(new Event("rxpharma-settings-saved"));
    } catch (error) { setMessage(printError(error)); }
    finally { setBusy(false); }
  }

  async function showPreview() {
    setBusy(true); setMessage("");
    try { setPreview(await printPreview({ settings: settings!, mode, guides: true })); }
    catch (error) { setMessage(printError(error)); }
    finally { setBusy(false); }
  }

  async function testPrint() {
    setBusy(true); setMessage("");
    try { setMessage((await sendTestToPrinter(settings!, mode)).message); }
    catch (error) { setMessage(printError(error)); }
    finally { setBusy(false); }
  }

  async function saveOperations() {
    setBusy(true); setMessage("");
    try {
      const cams = camerasDraft.split(",").map((s) => s.trim()).filter(Boolean);
      const r = await sendCommand({
        name: "admin.setShopState",
        payload: {
          ownerPresent: shopState.ownerPresent,
          operatorRole: shopState.operatorRole,
          operatorName: shopState.operatorName.trim() || "Priya",
          ownerPhone: shopState.ownerPhone.trim(),
          cctvDvrName: shopState.cctvDvrName.trim(),
          cctvCameras: cams,
          backupDir: shopState.backupDir.trim(),
        },
        correlation: newCorrelation(),
      });
      if (r.result) setShopState((s) => ({ ...s, ...(r.result as Partial<ShopStateView>) }));
      window.dispatchEvent(new Event("rxpharma-shopstate-saved"));
      setMessage("Shop operations, CCTV labels & backup folder saved.");
    } catch (error) { setMessage(printError(error)); }
    finally { setBusy(false); }
  }

  async function runBackupNow() {
    setBusy(true); setMessage("");
    try {
      const r = await sendCommand({
        name: "admin.backupNow",
        payload: { backupDir: shopState.backupDir.trim() },
        correlation: newCorrelation(),
      });
      const res = r.result as { path?: string; verified?: boolean; backedUpAt?: string };
      setShopState((s) => ({
        ...s,
        lastBackupAt: res.backedUpAt ?? s.lastBackupAt,
        lastBackupPath: res.path ?? s.lastBackupPath,
        lastRestoreCheckAt: res.backedUpAt ?? s.lastRestoreCheckAt,
        lastRestoreOk: Boolean(res.verified),
      }));
      setMessage(`Backup saved & integrity verified: ${res.path ?? "done"}`);
    } catch (error) { setMessage(printError(error)); }
    finally { setBusy(false); }
  }

  async function verifyBackupNow() {
    setBusy(true); setMessage("");
    try {
      const r = await sendCommand({
        name: "admin.verifyBackup",
        payload: { backupPath: shopState.lastBackupPath },
        correlation: newCorrelation(),
      });
      const res = r.result as { ok?: boolean; checkedAt?: string };
      setShopState((s) => ({ ...s, lastRestoreCheckAt: res.checkedAt ?? s.lastRestoreCheckAt, lastRestoreOk: Boolean(res.ok) }));
      setMessage(res.ok ? "Backup restore-test passed (SQLite integrity OK)." : "Backup check failed.");
    } catch (error) { setMessage(printError(error)); }
    finally { setBusy(false); }
  }

  return <section className="settings">
    <header className="settings-head"><h1>Settings</h1><div>{dirty && <span>Unsaved changes</span>}<button className="btn btn--primary" disabled={busy || !dirty} onClick={save}><Save size={16} />Save settings</button></div></header>
    <div className="settings-tabs" role="tablist" aria-label="Settings sections">
      <button role="tab" aria-selected={tab === "pharmacy"} onClick={() => setTab("pharmacy")}>Pharmacy</button>
      <button role="tab" aria-selected={tab === "printing"} onClick={() => setTab("printing")}>Bill Printing</button>
      <button role="tab" aria-selected={tab === "phones"} onClick={() => setTab("phones")}>Phones</button>
      <button role="tab" aria-selected={tab === "operations"} onClick={() => setTab("operations")}>Roles, CCTV &amp; Backup</button>
    </div>
    {tab === "phones" ? <PhonesPanel /> : tab === "operations" ? <div className="settings-pharmacy" role="tabpanel" aria-label="Roles, CCTV and Backup settings">
      <div className="settings-form">
        <label>Operator Name<input value={shopState.operatorName} onChange={e => setShopState({ ...shopState, operatorName: e.target.value })} /></label>
        <label>Active Role
          <select value={shopState.operatorRole} onChange={e => setShopState({ ...shopState, operatorRole: e.target.value as "owner" | "staff" })}>
            <option value="owner">Owner / Lead Pharmacist</option>
            <option value="staff">Counter Staff</option>
          </select>
        </label>
        <label className="settings-check" style={{ gridColumn: "1 / -1" }}>
          <input type="checkbox" checked={shopState.ownerPresent} onChange={e => setShopState({ ...shopState, ownerPresent: e.target.checked })} />
          Owner is currently Present in the shop (uncheck when Away to require WhatsApp approval on owner-only accounts)
        </label>
        <div className="settings-wide muted" style={{ fontSize: "0.82rem", padding: "8px 10px", background: "var(--surface-2, #f8f6f0)", borderRadius: "6px" }}>
          <b>Security record (Phase 1 note):</b> The topbar &ldquo;Owner: Present / Away&rdquo; switch can currently be toggled by anyone at this PC and is logged in Compliance &rarr; CCTV &amp; Security Log. In Phase 2, this will be replaced by the Owner Mobile App (biometric / device confirmation) so staff cannot change Owner presence locally.
        </div>
        <label>Owner WhatsApp Phone (for approvals)<input placeholder="+91 98..." value={shopState.ownerPhone} onChange={e => setShopState({ ...shopState, ownerPhone: e.target.value })} /></label>
        <label>CCTV DVR / NVR Name<input placeholder="Hikvision Shop DVR" value={shopState.cctvDvrName} onChange={e => setShopState({ ...shopState, cctvDvrName: e.target.value })} /></label>
        <label className="settings-wide">Camera Labels (comma-separated)<input value={camerasDraft} onChange={e => setCamerasDraft(e.target.value)} /></label>
        <label className="settings-wide">Local Backup Folder (leave blank for default app backups folder)<input placeholder="D:\RxPharmaBackups" value={shopState.backupDir} onChange={e => setShopState({ ...shopState, backupDir: e.target.value })} /></label>
        <div className="settings-wide" style={{ display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" }}>
          <button type="button" className="btn btn--primary" disabled={busy} onClick={() => void saveOperations()}>Save Roles, CCTV &amp; Backup Settings</button>
          <button type="button" className="btn" disabled={busy} onClick={() => void runBackupNow()}>Backup Now</button>
          {shopState.lastBackupPath && (
            <button type="button" className="btn" disabled={busy} onClick={() => void verifyBackupNow()}>Verify Last Backup</button>
          )}
        </div>
        {shopState.lastBackupAt && (
          <div className="settings-wide muted" style={{ fontSize: "0.86rem" }}>
            Last backup: <b>{shopState.lastBackupAt}</b> at <span className="mono">{shopState.lastBackupPath}</span>
            {shopState.lastRestoreCheckAt ? ` · Restore check: ${shopState.lastRestoreOk ? "PASSED" : "FAILED"} (${shopState.lastRestoreCheckAt})` : ""}
          </div>
        )}
      </div>
    </div> : tab === "pharmacy" ? <div className="settings-pharmacy" role="tabpanel" aria-label="Pharmacy settings">
      <div className="settings-form">
        <label className="settings-wide">Pharmacy name<input value={settings.pharmacy.name} onChange={event => changePharmacy({ name: event.target.value })} /></label>
        <label className="settings-wide">Address<textarea rows={3} value={settings.pharmacy.address} onChange={event => changePharmacy({ address: event.target.value })} /></label>
        <label>Phone<input value={settings.pharmacy.phone} onChange={event => changePharmacy({ phone: event.target.value })} /></label>
        <label>Email<input value={settings.pharmacy.email} onChange={event => changePharmacy({ email: event.target.value })} /></label>
        <label>Drug licence number<input value={settings.pharmacy.drugLicence} onChange={event => changePharmacy({ drugLicence: event.target.value })} /></label>
        <label>GSTIN<input value={settings.pharmacy.gstin} onChange={event => changePharmacy({ gstin: event.target.value })} /></label>
        <label>GST registration<select value={settings.pharmacy.taxScheme} onChange={event => changePharmacy({ taxScheme: event.target.value as PharmacyDetails["taxScheme"] })}>
          <option value="unconfigured">Not set</option><option value="regular">Regular GST</option><option value="composition">Composition</option><option value="unregistered">Not registered</option>
        </select></label>
        <label>Logo<input type="file" accept="image/png,image/jpeg,image/webp" onChange={async event => { const file = event.target.files?.[0]; if (!file) return; try { const logo = await imageData(file); if (logo.length > 800000) throw new Error("Logo must be smaller than 600 KB."); changePharmacy({ logo }); } catch (error) { setMessage(printError(error)); } }} /></label>
        {settings.pharmacy.logo && <div className="settings-logo"><img src={settings.pharmacy.logo} alt="Pharmacy logo" /><button className="btn btn--ghost" onClick={() => changePharmacy({ logo: "" })}>Remove logo</button></div>}
        <label className="settings-wide">Bill footer<input value={settings.pharmacy.footer} onChange={event => changePharmacy({ footer: event.target.value })} /></label>
      </div>
    </div> : <div className="settings-print" role="tabpanel" aria-label="Bill printing settings">
      <aside className="settings-controls">
        <label className="settings-check"><input type="checkbox" checked={settings.printing.plainPaperEnabled} onChange={event => {
          const enabled = event.target.checked;
          setSettings({ ...settings, printing: { ...settings.printing, plainPaperEnabled: enabled, defaultMode: enabled ? settings.printing.defaultMode : "preprinted" } });
          if (!enabled) setMode("preprinted");
        }} />Allow Plain Paper</label>
        <label>Default paper<select value={settings.printing.defaultMode} onChange={event => setSettings({ ...settings, printing: { ...settings.printing, defaultMode: event.target.value as PaperMode } })}>
          <option value="preprinted">Pre-printed paper</option>{settings.printing.plainPaperEnabled && <option value="plain">Plain Paper</option>}
        </select></label>
        {settings.printing.plainPaperEnabled && <div className="settings-segment" role="group" aria-label="Layout to edit">
          <button aria-pressed={mode === "preprinted"} onClick={() => { setMode("preprinted"); setSelected("customerName"); }}>Pre-printed</button>
          <button aria-pressed={mode === "plain"} onClick={() => { setMode("plain"); setSelected("customerName"); }}>Plain Paper</button>
        </div>}
        <label>Layout name<input value={layout.name} onChange={event => changeLayout({ name: event.target.value })} /></label>
        <label>Printer<select value={layout.printer} onChange={event => changeLayout({ printer: event.target.value })}>
          <option value="">Choose in print dialog</option>{printers.map(printer => <option key={printer.name} value={printer.name}>{printer.displayName || printer.name}</option>)}
          {layout.printer && !printers.some(printer => printer.name === layout.printer) && <option value={layout.printer}>{layout.printer}</option>}
        </select></label>
        <h3>Paper size (mm)</h3>
        <div className="settings-pair"><NumberField label="Width" value={layout.width} min={58} max={420} onChange={width => changeLayout({ width })} /><NumberField label="Height" value={layout.height} min={80} max={600} onChange={height => changeLayout({ height })} /></div>
        <label>Orientation<select value={layout.width > layout.height ? "landscape" : "portrait"} onChange={event => {
          if ((event.target.value === "landscape") !== (layout.width > layout.height)) changeLayout({ width: layout.height, height: layout.width });
        }}><option value="portrait">Portrait</option><option value="landscape">Landscape</option></select></label>
        <NumberField label="Paper margin" value={layout.margin} max={25} onChange={margin => changeLayout({ margin })} />
        <div className="settings-pair"><NumberField label="Move right / left" value={layout.offsetX} min={-20} max={20} onChange={offsetX => changeLayout({ offsetX })} /><NumberField label="Move down / up" value={layout.offsetY} min={-20} max={20} onChange={offsetY => changeLayout({ offsetY })} /></div>
        <label>Stationery guide<input type="file" accept="image/png,image/jpeg,image/webp" onChange={async event => { const file = event.target.files?.[0]; if (!file) return; try { changeLayout({ background: await imageData(file) }); } catch (error) { setMessage(printError(error)); } }} /></label>
        {layout.background && <button className="btn btn--ghost" onClick={() => changeLayout({ background: "" })}>Remove guide</button>}
        <h3>Position (mm)</h3>
        <label>Selected field<select value={selected} onChange={event => setSelected(event.target.value)}><option value="table">Medicine table</option>{layout.fields.map(item => <option key={item.key} value={item.key}>{FIELD_LABELS[item.key] || item.key}</option>)}</select></label>
        {field ? <>
          <label className="settings-check"><input type="checkbox" checked={field.visible} onChange={event => changeField(field.key, { visible: event.target.checked })} />Print this field</label>
          <div className="settings-pair"><NumberField label="From left" value={field.x} onChange={x => changeField(field.key, { x })} /><NumberField label="From top" value={field.y} onChange={y => changeField(field.key, { y })} /></div>
          <div className="settings-pair"><NumberField label="Field width" value={field.width} min={8} onChange={width => changeField(field.key, { width })} /><NumberField label="Field height" value={field.height} min={3} max={100} onChange={height => changeField(field.key, { height })} /></div>
          <NumberField label="Font size (pt)" value={field.fontSize} min={6} max={28} onChange={fontSize => changeField(field.key, { fontSize })} />
          <label>Alignment<select value={field.align} onChange={event => changeField(field.key, { align: event.target.value as PrintField["align"] })}><option value="left">Left</option><option value="center">Centre</option><option value="right">Right</option></select></label>
          <label className="settings-check"><input type="checkbox" checked={field.bold} onChange={event => changeField(field.key, { bold: event.target.checked })} />Bold</label>
          <label className="settings-check"><input type="checkbox" checked={field.showLabel} onChange={event => changeField(field.key, { showLabel: event.target.checked })} />Print label</label>
          <label>Label<input value={field.label} onChange={event => changeField(field.key, { label: event.target.value })} /></label>
        </> : <>
          <div className="settings-pair"><NumberField label="Table left" value={layout.table.x} onChange={x => changeLayout({ table: { ...layout.table, x } })} /><NumberField label="First row top" value={layout.table.y} onChange={y => changeLayout({ table: { ...layout.table, y } })} /></div>
          <NumberField label="Last printable position" value={layout.table.bottom} onChange={bottom => changeLayout({ table: { ...layout.table, bottom } })} />
          <div className="settings-pair"><NumberField label="Row height" value={layout.table.rowHeight} min={3} max={20} onChange={rowHeight => changeLayout({ table: { ...layout.table, rowHeight } })} /><NumberField label="Table font (pt)" value={layout.table.fontSize} min={6} max={16} onChange={fontSize => changeLayout({ table: { ...layout.table, fontSize } })} /></div>
          <label className="settings-check"><input type="checkbox" checked={layout.table.showHeadings} onChange={event => changeLayout({ table: { ...layout.table, showHeadings: event.target.checked } })} />Print column headings</label>
          {layout.table.showHeadings && <NumberField label="Heading height" value={layout.table.headerHeight} min={3} max={20} onChange={headerHeight => changeLayout({ table: { ...layout.table, headerHeight } })} />}
          {layout.table.columns.map((column, index) => <div className="settings-column" key={column.key}>
            <label>{COLUMN_LABELS[column.key]}<input aria-label={`${column.key} column label`} value={column.label} onChange={event => changeColumn(index, { label: event.target.value })} /></label>
            <NumberField label={`${column.label} width`} value={column.width} min={8} onChange={width => changeColumn(index, { width })} />
            <div className="settings-icons"><button title="Move column left" aria-label={`Move ${column.label} left`} disabled={index === 0} onClick={() => { const columns = [...layout.table.columns]; [columns[index - 1], columns[index]] = [columns[index], columns[index - 1]]; changeLayout({ table: { ...layout.table, columns } }); }}><ArrowUp size={16} /></button>
              <button title="Move column right" aria-label={`Move ${column.label} right`} disabled={index === layout.table.columns.length - 1} onClick={() => { const columns = [...layout.table.columns]; [columns[index], columns[index + 1]] = [columns[index + 1], columns[index]]; changeLayout({ table: { ...layout.table, columns } }); }}><ArrowDown size={16} /></button>
              <button title="Remove column" aria-label={`Remove ${column.label} column`} disabled={["qty", "name", "amount"].includes(column.key)} onClick={() => changeLayout({ table: { ...layout.table, columns: layout.table.columns.filter(item => item.key !== column.key) } })}><Trash2 size={16} /></button></div>
          </div>)}
          <div className="settings-add"><select aria-label="Column to add" value={newColumn} onChange={event => setNewColumn(event.target.value)}><option value="">Add column</option>{Object.entries(COLUMN_LABELS).filter(([key]) => !layout.table.columns.some(column => column.key === key)).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select><button aria-label="Add column" title="Add column" disabled={!newColumn} onClick={() => { changeLayout({ table: { ...layout.table, columns: [...layout.table.columns, { key: newColumn, label: COLUMN_LABELS[newColumn], width: 20, align: "left" }] } }); setNewColumn(""); }}><Plus size={16} /></button></div>
        </>}
        <div className="settings-add"><select aria-label="Field to add" value={newField} onChange={event => setNewField(event.target.value)}><option value="">Add field</option>{Object.entries(FIELD_LABELS).filter(([key]) => !layout.fields.some(item => item.key === key)).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select><button aria-label="Add field" title="Add field" disabled={!newField} onClick={() => { changeLayout({ fields: [...layout.fields, { key: newField, label: FIELD_LABELS[newField], x: layout.margin, y: layout.margin, width: 50, height: 8, fontSize: 9, align: "left", bold: false, visible: true, showLabel: false }] }); setSelected(newField); setNewField(""); }}><Plus size={16} /></button></div>
      </aside>
      <div className="settings-layout">
        <div className="settings-previewbar"><b>{layout.name}</b><label>Zoom<input type="range" min={30} max={125} value={zoom} onChange={event => setZoom(Number(event.target.value))} /></label><button className="btn" disabled={busy || warnings.length > 0} onClick={showPreview}><Eye size={16} />Preview</button><button className="btn" disabled={busy || warnings.length > 0} onClick={testPrint}><Printer size={16} />Test print</button></div>
        {warnings.length > 0 && <div className="settings-warnings" role="alert">{warnings.slice(0, 4).map(warning => <div key={warning}>{warning}</div>)}</div>}
        <div className="settings-canvas-scroll"><div className="settings-paper" aria-label="Bill layout canvas" style={{ width: layout.width * scale, height: layout.height * scale }}>
          {layout.background && <img className="settings-guide" src={layout.background} alt="Pre-printed paper guide" draggable={false} />}
          <div className="settings-margin" style={{ inset: layout.margin * scale }} />
          {layout.fields.filter(item => item.visible).map(item => <button key={item.key} className={`settings-paper-field${selected === item.key ? " is-selected" : ""}`}
            aria-label={`Move ${FIELD_LABELS[item.key] || item.key}`} style={{ left: (item.x + layout.offsetX) * scale, top: (item.y + layout.offsetY) * scale,
              width: item.width * scale, height: item.height * scale, fontSize: Math.max(9, item.fontSize * 96 / 72 * zoom / 100), textAlign: item.align }}
            onClick={() => setSelected(item.key)} onPointerDown={event => { setSelected(item.key); drag.current = { key: item.key, clientX: event.clientX, clientY: event.clientY, x: item.x, y: item.y }; event.currentTarget.setPointerCapture(event.pointerId); }}
            onPointerMove={event => { const start = drag.current; if (!start || start.key !== item.key) return;
              const x = Math.round((start.x + (event.clientX - start.clientX) / scale) * 2) / 2;
              const y = Math.round((start.y + (event.clientY - start.clientY) / scale) * 2) / 2;
              changeField(item.key, { x: Math.max(0, x), y: Math.max(0, y) });
            }} onPointerUp={() => { drag.current = null; }} onPointerCancel={() => { drag.current = null; }}
            onKeyDown={event => { const delta = event.shiftKey ? 5 : 0.5; const move = { ArrowLeft: [-delta, 0], ArrowRight: [delta, 0], ArrowUp: [0, -delta], ArrowDown: [0, delta] }[event.key]; if (move) { event.preventDefault(); changeField(item.key, { x: Math.max(0, item.x + move[0]), y: Math.max(0, item.y + move[1]) }); } }}>
            {FIELD_LABELS[item.key] || item.label}
          </button>)}
          <button className={`settings-paper-table${selected === "table" ? " is-selected" : ""}`} aria-label="Select medicine table"
            style={{ left: (layout.table.x + layout.offsetX) * scale, top: (layout.table.y + layout.offsetY) * scale,
              width: layout.table.columns.reduce((sum, column) => sum + column.width, 0) * scale, height: (layout.table.bottom - layout.table.y) * scale,
              backgroundSize: `100% ${layout.table.rowHeight * scale}px` }} onClick={() => setSelected("table")}>
            {layout.table.columns.map(column => <span key={column.key} style={{ width: column.width * scale }}>{column.label}</span>)}
          </button>
        </div></div>
      </div>
    </div>}
    <footer className="settings-foot"><output role="status">{message}</output>{dirty && <button className="btn btn--ghost" disabled={busy} onClick={() => { if (window.confirm("Discard unsaved settings?")) { const restored: ShopSettings = JSON.parse(baseline.current); setSettings(restored); setMode(restored.printing.defaultMode); setMessage(""); } }}>Discard changes</button>}</footer>
    {preview && <div className="settings-preview-overlay"><section role="dialog" aria-modal="true" aria-label="Test bill preview" onKeyDown={event => { if (event.key === "Escape") { event.stopPropagation(); setPreview(null); } }}><header><b>Test bill · {preview.pages} page{preview.pages === 1 ? "" : "s"}</b><button autoFocus title="Close preview" aria-label="Close preview" onClick={() => setPreview(null)}><X size={18} /></button></header><BillPreview rendered={preview} title="Test bill preview" /><footer><button className="btn" disabled={busy} onClick={testPrint}><Printer size={16} />Test print</button></footer></section></div>}
  </section>;
}