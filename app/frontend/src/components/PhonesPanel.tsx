import { useCallback, useEffect, useRef, useState } from "react";
import QRCode from "qrcode";
import { Smartphone, ShieldAlert, Trash2, Wifi, WifiOff } from "lucide-react";
import {
  fixFirewall, listDevices, networkStatus, revokeDevice, setNetwork, startPairing, subscribeChanges,
  type NetworkStatus, type PairedDevice,
} from "../ipc";
import { PrintMatLinks, useMatLayouts } from "./MatPanel";

const STATION_ID = /^[A-Za-z0-9_-]{1,40}$/;

function describe(error: unknown): string {
  if (error && typeof error === "object" && "message" in error) return String((error as { message: unknown }).message);
  return String(error);
}

function ago(iso: string): string {
  if (!iso) return "never";
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 90) return "just now";
  if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)} h ago`;
  return new Date(iso).toLocaleDateString();
}

type Pairing = { qr: string; image: string; expiresAt: number };

/** Settings → Phones: let phones reach this PC, pair one by QR, and remove a lost one.
 *  Pairing finishes on the phone; this screen hears it on the live channel. */
export function PhonesPanel() {
  const [status, setStatus] = useState<NetworkStatus | null>(null);
  const [devices, setDevices] = useState<PairedDevice[]>([]);
  const [pairing, setPairing] = useState<Pairing | null>(null);
  const [left, setLeft] = useState(0);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [station, setStation] = useState("main");
  const layouts = useMatLayouts();
  const known = useRef(new Set<string>());

  const refresh = useCallback(async () => {
    try {
      const [net, list] = await Promise.all([networkStatus(), listDevices()]);
      setStatus(net);
      setDevices(list);
      return list;
    } catch (error) {
      setMessage(describe(error));
      return null;
    }
  }, []);

  useEffect(() => { void refresh().then(list => { list?.forEach(d => known.current.add(d.deviceId)); }); }, [refresh]);

  // A phone that finishes pairing shows up here at once, and the QR is put away.
  useEffect(() => subscribeChanges(["device"], async () => {
    const list = await refresh();
    const added = list?.find(d => !known.current.has(d.deviceId));
    list?.forEach(d => known.current.add(d.deviceId));
    if (added && pairing) {
      setPairing(null);
      setMessage(`Paired: ${added.name}${added.owner ? ` (${added.owner})` : ""}.`);
    }
  }, () => void refresh()), [refresh, pairing]);

  useEffect(() => {
    if (!pairing) return;
    const tick = () => {
      const seconds = Math.max(0, Math.round((pairing.expiresAt - Date.now()) / 1000));
      setLeft(seconds);
      if (seconds === 0) { setPairing(null); setMessage("The pairing code expired. Show a new one when the phone is ready."); }
    };
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [pairing]);

  async function toggle(enabled: boolean) {
    setBusy(true); setMessage("");
    try {
      setStatus(await setNetwork(enabled));
      if (!enabled) setPairing(null);
    } catch (error) { setMessage(describe(error)); }
    finally { setBusy(false); }
  }

  async function pair() {
    if (!STATION_ID.test(station)) { setMessage("A station name uses letters, numbers, - and _ only (up to 40)."); return; }
    setBusy(true); setMessage("");
    try {
      const started = await startPairing("phone", station);
      const image = await QRCode.toDataURL(started.qr, { errorCorrectionLevel: "M", margin: 2, width: 280 });
      setPairing({ qr: started.qr, image, expiresAt: Date.now() + started.expiresIn * 1000 });
    } catch (error) { setMessage(describe(error)); }
    finally { setBusy(false); }
  }

  async function remove(device: PairedDevice) {
    if (!window.confirm(`Remove ${device.name}? It stops working with this shop at once.`)) return;
    setBusy(true); setMessage("");
    try { await revokeDevice(device.deviceId); await refresh(); setMessage(`${device.name} removed.`); }
    catch (error) { setMessage(describe(error)); }
    finally { setBusy(false); }
  }

  async function firewall() {
    setBusy(true);
    try { setMessage((await fixFirewall()).message); }
    catch (error) { setMessage(describe(error)); }
    finally { setBusy(false); }
  }

  const active = devices.filter(d => !d.revoked);
  const removed = devices.filter(d => d.revoked);

  return <div className="settings-phones" role="tabpanel" aria-label="Phone settings">
    <section className="phones-card">
      <h3>{status?.running ? <Wifi size={18} /> : <WifiOff size={18} />} Phones on the shop Wi-Fi</h3>
      <label className="settings-check">
        <input type="checkbox" disabled={busy || !status} checked={Boolean(status?.enabled)}
          onChange={event => void toggle(event.target.checked)} />
        Let phones connect to this PC
      </label>
      {status?.enabled && <dl className="phones-facts">
        <dt>This PC</dt><dd>{status.serverName}</dd>
        <dt>Address</dt><dd>{status.hosts.length ? status.hosts.map(h => `${h}:${status.port}`).join(", ") : "not connected to a network"}</dd>
        <dt>Status</dt><dd>{status.running ? "Ready for phones" : "Not listening - check that no other program uses the port"}</dd>
      </dl>}
      {status?.enabled && status.firewall === "missing" && <div className="phones-warn" role="alert">
        <ShieldAlert size={16} /> Windows Firewall may block phones.
        <button className="btn btn--sm" disabled={busy} onClick={() => void firewall()}>Allow phones through the firewall</button>
      </div>}
    </section>

    <section className="phones-card">
      <h3><Smartphone size={18} /> Pair a phone</h3>
      {!pairing ? <>
        <p className="muted">Open the RxPharma app on the phone, tap <b>Pair with shop</b>, and point it at the code that appears here.</p>
        <label className="settings-check">Station name
          <input value={station} maxLength={40} aria-label="Station name" onChange={event => setStation(event.target.value.trim())} />
        </label>
        <p className="muted">The phone scans to this station. Keep <b>main</b> unless the shop has more than one scanning place.</p>
        <button className="btn btn--primary" disabled={busy || !status?.running} onClick={() => void pair()}>Show pairing code</button>
        {!status?.running && <p className="muted">Turn on "Let phones connect" first.</p>}
      </> : <div className="phones-qr">
        <img src={pairing.image} alt="Pairing code for the RxPharma phone app" width={280} height={280} />
        <p>Scan this with the phone. It works once and expires in <b>{Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</b>.</p>
        <button className="btn btn--ghost" onClick={() => setPairing(null)}>Cancel</button>
      </div>}
    </section>

    <section className="phones-card">
      <h3>Scanning mats</h3>
      <p className="muted">Print a mat at full size (do not scale to fit), lay strips in its boxes and photograph it from the phone while receiving goods.</p>
      <PrintMatLinks layouts={layouts} />
    </section>

    <section className="phones-card">
      <h3>Paired phones</h3>
      {active.length === 0 ? <p className="muted">No phones paired yet.</p> : <table className="phones-list">
        <thead><tr><th>Phone</th><th>Belongs to</th><th>Last seen</th><th aria-label="Remove" /></tr></thead>
        <tbody>{active.map(d => <tr key={d.deviceId}>
          <td>{d.name}</td><td>{d.owner || "-"}</td><td>{ago(d.lastSeenAt)}</td>
          <td><button className="btn btn--sm btn--ghost" disabled={busy} title={`Remove ${d.name}`} aria-label={`Remove ${d.name}`} onClick={() => void remove(d)}><Trash2 size={14} />Remove</button></td>
        </tr>)}</tbody>
      </table>}
      {removed.length > 0 && <p className="muted">{removed.length} removed phone{removed.length === 1 ? "" : "s"} can no longer connect.</p>}
    </section>
    {message && <output role="status" className="phones-message">{message}</output>}
  </div>;
}
