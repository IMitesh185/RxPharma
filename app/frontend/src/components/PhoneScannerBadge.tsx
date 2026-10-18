import { Smartphone } from "lucide-react";

/** Small status line: whether a paired phone is ready to scan to this screen. */
export function PhoneScannerBadge({ connected }: { connected: boolean }) {
  return <span className={`phone-badge${connected ? " phone-badge--on" : ""}`}
    title={connected ? "A paired phone is ready to scan to this screen." : "Open the RxPharma app on a paired phone to scan here."}>
    <Smartphone size={12} aria-hidden="true" />{connected ? "Phone scanner connected" : "No phone connected"}
  </span>;
}
