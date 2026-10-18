/** Live camera preview — the aiming aid, not the reader.
 *
 * A strip is read in about a second, but only if it is held square, in focus and
 * close enough. None of that is knowable from a beep after the fact, so the
 * pharmacist gets to see what the lens sees while they are still holding the
 * strip. The frame is shown letterboxed (`object-fit: contain`) on purpose: a
 * cropped preview would hide exactly the framing error we are trying to expose.
 *
 * Reading, matching and the outcome sound come later; this only proves a camera
 * can be opened, chosen and aimed.
 */
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Camera } from "lucide-react";
import { readStrip, type StripReadResult } from "../ipc";
import { ScanResolution } from "./ScanResolution";

const DEVICE_KEY = "rx.camera.deviceId";
const BURST = 6;              // frames per press
const BURST_GAP_MS = 90;

const pendingKey = (contextId: string) => `rx.scan.pending.v1:${contextId}`;

function storedScan(contextId: string): StripReadResult | null {
  try { return JSON.parse(sessionStorage.getItem(pendingKey(contextId)) || "null"); }
  catch { return null; }
}

/** How much fine detail a frame holds, as gradient energy over its centre.
 *
 *  A hand-held strip drifts in and out of focus, so the frame that happens to be
 *  captured is rarely the best one available. Scoring is done here rather than by
 *  reading several frames because OCR costs seconds per frame and this costs
 *  under a millisecond — and it is measured on the centre at full resolution,
 *  since downscaling destroys exactly the high-frequency detail being measured. */
function sharpness(canvas: HTMLCanvasElement): number {
  const w = Math.min(480, canvas.width);
  const h = Math.min(270, canvas.height);
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return 0;
  const { data } = ctx.getImageData((canvas.width - w) >> 1, (canvas.height - h) >> 1, w, h);
  let total = 0;
  for (let y = 0; y < h; y++) {
    for (let x = 1; x < w; x++) {
      const i = (y * w + x) * 4;
      const grey = data[i] * 0.299 + data[i + 1] * 0.587 + data[i + 2] * 0.114;
      const prev = data[i - 4] * 0.299 + data[i - 3] * 0.587 + data[i - 2] * 0.114;
      const d = grey - prev;
      total += d * d;
    }
  }
  return total / (w * h);
}

type Status = "idle" | "starting" | "live" | "denied" | "none" | "insecure" | "error";

const MESSAGE: Record<Status, string> = {
  idle: "Camera is off.",
  starting: "Starting the camera…",
  live: "",
  denied: "Camera blocked. Allow it from the browser address bar, then press Start.",
  none: "No camera found. Plug one in and press Start.",
  insecure: "A camera can only be opened over https:// or localhost.",
  error: "The camera could not be opened.",
};

export type PhoneStrip = { id: string; result: StripReadResult };

export function StripCamera({ label = "Camera", contextId = "", onIdentified, onPendingChange, incoming, onIncomingHandled, badge }: {
  label?: string;
  contextId?: string;
  onIdentified: (result: StripReadResult, medId: string) => Promise<void>;
  onPendingChange?: (pending: boolean) => void;
  incoming?: PhoneStrip[];
  onIncomingHandled?: (id: string) => void;
  badge?: ReactNode;
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [chosen, setChosen] = useState(() => localStorage.getItem(DEVICE_KEY) || "");
  const [activeId, setActiveId] = useState("");
  const [status, setStatus] = useState<Status>("idle");
  const [detail, setDetail] = useState("");
  const [size, setSize] = useState("");
  const [on, setOn] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [focusScore, setFocusScore] = useState<number | null>(null);
  const [pending, setPending] = useState<StripReadResult | null>(() => storedScan(contextId));
  const [result, setResult] = useState<StripReadResult | null>(pending);
  const [resolving, setResolving] = useState(false);
  const [photo, setPhoto] = useState("");
  const photoRef = useRef("");
  const requestVersion = useRef(0);
  const seenIncoming = useRef(new Set<string>());
  const incomingBusy = useRef(false);
  const [drain, setDrain] = useState(0);
  useEffect(() => {
    onPendingChange?.(scanning || Boolean(pending));
    if (!contextId) return;
    try {
      if (pending) sessionStorage.setItem(pendingKey(contextId), JSON.stringify(pending));
      else sessionStorage.removeItem(pendingKey(contextId));
    } catch { /* The current screen still retains the unresolved scan. */ }
  }, [pending, scanning, contextId, onPendingChange]);

  useEffect(() => () => {
    requestVersion.current += 1;
    if (photoRef.current) URL.revokeObjectURL(photoRef.current);
  }, []);

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
  }, []);

  useEffect(() => {
    if (!on) {
      stop();
      setStatus("idle");
      setSize("");
      return;
    }

    let cancelled = false;

    (async () => {
      // Undefined on a plain-http origin: the browser hides cameras entirely there.
      if (!navigator.mediaDevices?.getUserMedia) {
        setStatus("insecure");
        return;
      }

      setStatus("starting");
      setDetail("");
      stop();

      const video: MediaTrackConstraints = { width: { ideal: 1920 }, height: { ideal: 1080 } };
      if (chosen) video.deviceId = { exact: chosen };

      try {
        const stream = await navigator.mediaDevices.getUserMedia({ video, audio: false });
        if (cancelled) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) videoRef.current.srcObject = stream;

        const track = stream.getVideoTracks()[0];
        const settings = track.getSettings();
        setActiveId(settings.deviceId || "");
        setSize(settings.width && settings.height ? `${settings.width} × ${settings.height}` : "");
        setDetail(track.label);
        setStatus("live");

        // Device labels stay blank until permission is granted, so enumerate after.
        const found = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
        if (!cancelled) setDevices(found);
      } catch (err) {
        if (cancelled) return;
        const name = err instanceof DOMException ? err.name : "";
        if (name === "NotAllowedError" || name === "SecurityError") setStatus("denied");
        else if (name === "NotFoundError" || name === "DevicesNotFoundError") setStatus("none");
        else if (chosen && (name === "OverconstrainedError" || name === "NotReadableError")) {
          // The remembered camera is gone or busy — fall back to whatever is there.
          localStorage.removeItem(DEVICE_KEY);
          setChosen("");
        } else {
          setStatus("error");
          setDetail(err instanceof Error ? err.message : String(err));
        }
      }
    })();

    return () => {
      cancelled = true;
      stop();
    };
  }, [on, chosen, stop]);

  // A USB camera plugged in after load should appear without a reload.
  useEffect(() => {
    const media = navigator.mediaDevices;
    if (!media?.addEventListener) return;
    const refresh = async () => {
      const found = (await media.enumerateDevices()).filter((d) => d.kind === "videoinput");
      setDevices(found);
    };
    media.addEventListener("devicechange", refresh);
    return () => media.removeEventListener("devicechange", refresh);
  }, []);

  const pick = (id: string) => {
    if (id) localStorage.setItem(DEVICE_KEY, id);
    else localStorage.removeItem(DEVICE_KEY);
    setChosen(id);
  };

  /** What happens to a finished read, whether the camera here or a phone took it.
   *  Only a confident read of a verified product with a batch and expiry that agree
   *  goes onto the bill by itself; everything else waits for the person. */
  const settle = useCallback(async (answer: StripReadResult, version: number) => {
    setResult(answer);
    if (answer.batchId && answer.medId && answer.medVerified && answer.expiryAgrees === "yes"
        && answer.verdict === "confident" && answer.read?.batch && answer.read.exp) {
      try {
        await onIdentified(answer, answer.medId);
        if (version === requestVersion.current) setPending(null);
      } catch (error) {
        if (version !== requestVersion.current) return;
        const rejected = { ...answer, verdict: "check" as const,
          reason: error instanceof Error ? error.message : "The item was not added to the bill." };
        setResult(rejected); setPending(rejected);
      }
    } else {
      setPending(answer);
    }
  }, [onIdentified]);

  const scan = useCallback(async () => {
    const video = videoRef.current;
    if (!video || status !== "live" || !video.videoWidth) return;

    const version = ++requestVersion.current;
    setScanning(true);
    setFocusScore(null);
    try {
      // Take a short burst and keep only the sharpest frame; a hand-held strip
      // drifts, and one lucky frame reads where the others will not.
      const pair = [document.createElement("canvas"), document.createElement("canvas")];
      for (const c of pair) { c.width = video.videoWidth; c.height = video.videoHeight; }
      let best = -1;
      let bestIndex = -1;
      for (let shot = 0; shot < BURST; shot++) {
        const canvas = pair[shot % 2 === 0 ? 0 : 1];
        const spare = bestIndex === (shot % 2 === 0 ? 0 : 1) ? pair[shot % 2 === 0 ? 1 : 0] : canvas;
        spare.getContext("2d")?.drawImage(video, 0, 0);
        const score = sharpness(spare);
        if (score > best) { best = score; bestIndex = pair.indexOf(spare); }
        if (shot < BURST - 1) await new Promise((r) => setTimeout(r, BURST_GAP_MS));
      }
      setFocusScore(Math.round(best));
      const chosen = pair[bestIndex < 0 ? 0 : bestIndex];
      const frame = await new Promise<Blob | null>((resolve) => chosen.toBlob(resolve, "image/jpeg", 0.92));
      if (!frame || version !== requestVersion.current) return;
      if (photoRef.current) URL.revokeObjectURL(photoRef.current);
      photoRef.current = URL.createObjectURL(frame);
      setPhoto(photoRef.current);

      // The strip names its own medicine; passing the selected line would let a
      // stale selection override what is physically in the pharmacist's hand.
      const answer = await readStrip("", frame);
      if (version !== requestVersion.current) return;
      await settle(answer, version);
    } catch (err) {
      if (version !== requestVersion.current) return;
      const failed: StripReadResult = {
        verdict: "unmatched", reason: err instanceof Error ? err.message : "the reader could not be reached",
        batchId: "", batchNo: "", expiryAgrees: "unknown", score: 0, runnerUp: 0, candidates: 0, medId: "", medName: "",
      };
      setResult(failed); setPending(failed);
    } finally {
      if (version === requestVersion.current) setScanning(false);
    }
  }, [status, settle]);

  // Strips read on a phone arrive one at a time and are judged exactly like a
  // strip read here: only a confident, verified read is added by itself. A scan
  // already waiting for the person is never overwritten, so phone reads queue.
  useEffect(() => {
    if (!incoming?.length || pending || scanning || incomingBusy.current) return;
    const next = incoming.find((item) => !seenIncoming.current.has(item.id));
    if (!next) return;
    seenIncoming.current.add(next.id);
    incomingBusy.current = true;
    const version = requestVersion.current;
    void (async () => {
      try { await settle(next.result, version); }
      finally {
        incomingBusy.current = false;
        onIncomingHandled?.(next.id);
        setDrain((count) => count + 1);
      }
    })();
  }, [incoming, pending, scanning, settle, onIncomingHandled, drain]);

  function cancelScan() {
    requestVersion.current += 1;
    setScanning(false); setPending(null); setResult(null); setResolving(false);
    if (photoRef.current) URL.revokeObjectURL(photoRef.current);
    photoRef.current = ""; setPhoto("");
  }

  const message = status === "error" && detail ? detail : MESSAGE[status];

  return (
    <section className="billing__panel billing__campanel">
      <header>
        {label}
        {badge}
        <div className="cam__ctl">
          {devices.length > 1 && (
            <select
              className="cam__pick"
              aria-label="Choose camera"
              value={chosen || activeId}
              onChange={(event) => pick(event.target.value)}
            >
              {devices.map((device, index) => (
                <option key={device.deviceId} value={device.deviceId}>
                  {device.label || `Camera ${index + 1}`}
                </option>
              ))}
            </select>
          )}
          <button className="cam__capture" onClick={scan} disabled={status !== "live" || scanning}
            aria-label={scanning ? "Reading strip" : pending ? "Rescan" : "Scan strip"}
            title={scanning ? "Reading strip" : pending ? "Rescan" : "Scan strip"} aria-busy={scanning || undefined}>
            <Camera aria-hidden="true" />
          </button>
          <button className="cam__toggle" onClick={() => setOn((value) => !value)}>
            {on ? "Stop" : "Start"}
          </button>
        </div>
      </header>
      <div className="cam__view">
        <video ref={videoRef} autoPlay muted playsInline />
        {status === "live"
          ? size && <span className="cam__res" title={detail}>{size}</span>
          : <p className="cam__msg">{message}</p>}
      </div>
      {(result || pending || scanning) && <div className="cam__foot">
        {result && <Verdict result={result} />}
        {scanning && <span role="status">Reading...</span>}
        {result && <ReadOut result={result} focus={focusScore} />}
        {(pending || scanning) && <div className="cam__pending">
          {pending && <p role="alert">Not added to bill. {pending.reason}</p>}
          <div className="cam__pending-actions">
            {pending && <button className="btn btn--sm" disabled={scanning} onClick={() => setResolving(true)}>Resolve manually</button>}
            <button className="btn btn--sm btn--ghost" onClick={cancelScan}>Cancel scan</button>
          </div>
        </div>}
      </div>}
      {resolving && pending && <ScanResolution result={pending} photo={photo} onClose={() => setResolving(false)}
        onConfirm={async (product, batch, verification) => {
          const resolved: StripReadResult = { ...pending, medId: product.productId, medName: product.brand,
            batchId: batch.batchId, batchNo: batch.batchNo, resolution: "manual", manualVerification: verification };
          await onIdentified(resolved, product.productId);
          setResult(resolved); setPending(null); setResolving(false);
        }} />}
    </section>
  );
}

/** What the strip itself said, shown whether or not it matched anything.
 *  Without this the only failure the pharmacist can see is "no", which cannot
 *  tell a camera that is not reading from a batch that is genuinely not stocked. */
function ReadOut({ result, focus }: { result: StripReadResult; focus: number | null }) {
  const said = result.read;
  const parts = [
    result.medName ? result.medName : "medicine —",
    said?.batch ? `B ${said.batch}` : "B —",
    said?.exp ? `E ${said.exp}` : "E —",
  ];
  const ms = result.timings?.totalMs;
  return (
    <span className="cam__readout" title={result.rawText || "nothing was read"}>
      {parts.join("  ")}{ms ? `  ${(ms / 1000).toFixed(1)}s` : ""}{focus !== null ? `  f${focus}` : ""}
    </span>
  );
}

/** What the read decided, in the pharmacist's terms rather than the algorithm's. */
function Verdict({ result }: { result: StripReadResult }) {
  const detail = [
    result.reason,
    result.medName ? `read as ${result.medName} (${result.medScore})` : "",
    result.candidates ? `batches: ${result.shelf?.join(", ") || result.candidates}` : "",
  ].filter(Boolean).join(" — ");

  if (result.resolution === "manual") {
    return <span className="cam__verdict cam__verdict--ok">Verified manually · {result.medName} · {result.batchNo}</span>;
  }
  if (result.verdict === "confident") {
    return <span className="cam__verdict cam__verdict--ok" title={detail}>✓ {result.medName} · {result.batchNo}</span>;
  }
  if (result.verdict === "check") {
    return <span className="cam__verdict cam__verdict--check" title={detail}>Check · {result.batchNo}</span>;
  }
  if (result.verdict === "ambiguous") {
    return <span className="cam__verdict cam__verdict--ambiguous" title={detail}>Which batch?</span>;
  }
  // The two failures mean opposite things, and the difference is the diagnosis.
  const text = result.medName ? `${result.medName} — batch?` : "Medicine not recognised";
  return <span className="cam__verdict cam__verdict--unmatched" title={detail}>{text}</span>;
}

