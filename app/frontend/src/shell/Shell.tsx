import { useEffect, useRef, useState, type ReactNode } from "react";
import { Menu, Settings as SettingsIcon, X } from "lucide-react";
import { Notifications } from "./Notifications";
import { newCorrelation, runQuery, sendCommand } from "../ipc";
import type { ShopSettings } from "../printing";
import type { ShopStateView } from "../types";

const SHOP_NAME = "Sunrise Medical & General Stores";

type NavItem = { id: string; label: string; icon: string };
type NavGroup = { header?: string; items: NavItem[] };

// Existing routes, regrouped the way the shop thinks: what you do, then what you
// buy & stock, then the people & money side. Route ids are unchanged.
const NAV_GROUPS: NavGroup[] = [
  {
    items: [
      { id: "dashboard", label: "Dashboard", icon: "grid" },
      { id: "billing", label: "Sales", icon: "receipt" },
      { id: "bills", label: "Bills", icon: "receipt" },
    ],
  },
  {
    header: "Buy & Stock",
    items: [
      { id: "receiving", label: "Receiving", icon: "truck" },
      { id: "buying", label: "Buying", icon: "box" },
      { id: "distributors", label: "Distributors", icon: "dist" },
      { id: "returns", label: "Returns", icon: "calendar" },
      { id: "trail", label: "Stock trail", icon: "box" },
      { id: "compliance", label: "Compliance", icon: "shield" },
    ],
  },
  {
    header: "People & Money",
    items: [
      { id: "customers", label: "Customers", icon: "users" },
      { id: "doctors", label: "Doctors", icon: "steth" },
      { id: "udhar", label: "Udhaar", icon: "wallet" },
      { id: "delivery", label: "Deliveries", icon: "scooter" },
      { id: "reports", label: "Reports", icon: "chart" },
    ],
  },
];

function Icon({ name }: { name: string }) {
  const p: Record<string, ReactNode> = {
    grid: (<><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /></>),
    receipt: (<><path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3z" /><path d="M9 8h6M9 12h6" /></>),
    shop: (<><path d="M3 9l1.5-5h15L21 9M4 9h16v11H4zM9 20v-6h6v6" /></>),
    truck: (<><path d="M3 7h13v8H3zM16 10h4l1 3v2h-5" /><circle cx="7" cy="17.5" r="1.8" /><circle cx="17.5" cy="17.5" r="1.8" /></>),
    box: (<><path d="M3 7l9-4 9 4-9 4-9-4z" /><path d="M3 7v10l9 4 9-4V7" /></>),
    dist: (<><path d="M3 21V7l6-4 6 4v14" /><path d="M15 21V11l6 3v7" /><path d="M3 21h18M6.5 10h.01M6.5 14h.01M11.5 10h.01M11.5 14h.01" /></>),
    calendar: (<><rect x="3" y="4" width="18" height="17" rx="2" /><path d="M3 9h18M8 2v4M16 2v4" /></>),
    shield: (<><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z" /></>),
    users: (<><circle cx="12" cy="8" r="3.5" /><path d="M5 20c0-3.5 3-6 7-6s7 2.5 7 6" /></>),
    steth: (<><path d="M6 3v5a4 4 0 008 0V3" /><path d="M10 15a6 6 0 0012 0v-2" /><circle cx="20" cy="10" r="2" /></>),
    wallet: (<><rect x="3" y="6" width="18" height="12" rx="2" /><path d="M3 10h18M16 14h2" /></>),
    scooter: (<><circle cx="6" cy="18" r="2.4" /><circle cx="18" cy="18" r="2.4" /><path d="M8.4 18h7.2M18 18l-3-9h-3M4 7h4l2 6" /></>),
    chart: (<><path d="M4 20V4M4 20h16M8 20v-6M13 20v-9M18 20v-4" /></>),
  };
  return (<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.6}>{p[name]}</svg>);
}

export function Shell({ route, onNav, children }: { route: string; onNav: (r: string) => void; children: ReactNode }) {
  const [navOpen, setNavOpen] = useState(false);
  const [shopName, setShopName] = useState(SHOP_NAME);
  const [shopState, setShopState] = useState<ShopStateView>({
    ownerPresent: true, operatorRole: "owner", operatorName: "Priya",
    ownerPhone: "", cctvDvrName: "", cctvCameras: [], backupDir: "",
    lastBackupAt: "", lastBackupPath: "", lastRestoreCheckAt: "", lastRestoreOk: false,
  });
  const navigation = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const workspace = useRef<HTMLDivElement>(null);

  function closeNavigation() {
    setNavOpen(false);
    toggle.current?.focus();
  }

  useEffect(() => { setNavOpen(false); }, [route]);
  useEffect(() => {
    let mounted = true;
    const load = () => {
      runQuery<ShopSettings>({ name: "printing.getSettings", params: {} }).then(response => {
        if (mounted && response.data?.pharmacy?.name) setShopName(response.data.pharmacy.name);
      }).catch(() => {});
      runQuery<ShopStateView>({ name: "admin.getShopState", params: {} }).then(response => {
        if (mounted && response.data && typeof response.data.ownerPresent === "boolean") {
          setShopState(response.data);
        }
      }).catch(() => {});
    };
    void load();
    window.addEventListener("rxpharma-settings-saved", load);
    window.addEventListener("rxpharma-shopstate-saved", load);
    return () => {
      mounted = false;
      window.removeEventListener("rxpharma-settings-saved", load);
      window.removeEventListener("rxpharma-shopstate-saved", load);
    };
  }, []);

  async function togglePresence() {
    const next = !shopState.ownerPresent;
    setShopState((s) => ({ ...s, ownerPresent: next }));
    try {
      const r = await sendCommand({ name: "admin.setShopState", payload: { ownerPresent: next }, correlation: newCorrelation() });
      if (r.result && typeof r.result.ownerPresent === "boolean") {
        setShopState((s) => ({ ...s, ...(r.result as Partial<ShopStateView>) }));
      }
      window.dispatchEvent(new Event("rxpharma-shopstate-saved"));
    } catch { /* revert handled by next load */ }
  }
  useEffect(() => {
    if (workspace.current) workspace.current.inert = navOpen;
    if (!navOpen) return;
    navigation.current?.querySelector<HTMLButtonElement>(".navitem.is-active")?.focus();
    const onEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setNavOpen(false); toggle.current?.focus(); }
    };
    window.addEventListener("keydown", onEscape);
    return () => window.removeEventListener("keydown", onEscape);
  }, [navOpen]);

  return (
    <div className="app">
      {navOpen && <button className="rail__backdrop" tabIndex={-1} aria-label="Dismiss navigation" onClick={closeNavigation} />}
      <aside id="primary-navigation" className={`rail${navOpen ? " is-open" : ""}`} ref={navigation}
        onKeyDown={(event) => {
          if (!navOpen || event.key !== "Tab") return;
          const controls = navigation.current?.querySelectorAll<HTMLButtonElement>("button:not([hidden])");
          if (!controls?.length) return;
          const first = controls[0], last = controls[controls.length - 1];
          if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
          else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
        }}>
        <div className="rail__brand">
          <span className="rail__logo">Rx</span>
          <div className="rail__brandtext">
            <b>RxPharma</b>
            <span>Pharmacy OS</span>
          </div>
          <button className="rail__close" hidden={!navOpen} title="Close navigation" aria-label="Close navigation" onClick={closeNavigation}><X aria-hidden="true" /></button>
        </div>
        <nav className="rail__nav">
          {NAV_GROUPS.map((g, gi) => (
            <div
              className="rail__group"
              key={g.header ?? `g${gi}`}
              style={{ flexGrow: g.items.length + (g.header ? 0.55 : 0) }}
            >
              {g.header && <h6 className="rail__grouphd">{g.header}</h6>}
              {g.items.map((it) => (
                <button
                  key={it.id}
                  className={"navitem" + (route === it.id ? " is-active" : "")}
                  aria-current={route === it.id ? "page" : undefined}
                  onClick={() => { onNav(it.id); if (navOpen) closeNavigation(); }}
                >
                  <span className="navitem__ic"><Icon name={it.icon} /></span>
                  <span className="navitem__label">{it.label}</span>
                </button>
              ))}
            </div>
          ))}
        </nav>
        <div className="rail__settings"><button className={"navitem" + (route === "settings" ? " is-active" : "")}
          aria-current={route === "settings" ? "page" : undefined} onClick={() => { onNav("settings"); if (navOpen) closeNavigation(); }}>
          <span className="navitem__ic"><SettingsIcon size={19} aria-hidden="true" /></span><span className="navitem__label">Settings</span>
        </button></div>
        <div className="rail__foot">
          <span className="avatar">{(shopState.operatorName || "P").slice(0, 1).toUpperCase()}</span>
          <div className="who">
            <b>{shopState.operatorName || "Priya"}</b>
            <span>{shopState.operatorRole === "staff" ? "Counter Staff" : "Owner · Pharmacist"}</span>
          </div>
        </div>
      </aside>
      <div className="main" ref={workspace} aria-hidden={navOpen || undefined}>
        <header className="topbar">
          <button className="nav-toggle" ref={toggle} aria-controls="primary-navigation" aria-expanded={navOpen}
            aria-label="Open navigation" title="Open navigation" onClick={() => setNavOpen(true)}><Menu aria-hidden="true" /></button>
          <div className="topbar__shop">{shopName}</div>
          <button
            type="button"
            className={"presence-pill " + (shopState.ownerPresent ? "presence-pill--present" : "presence-pill--away")}
            title="Mark whether the owner/lead pharmacist is physically in the shop"
            onClick={() => void togglePresence()}
          >
            <span className="presence-pill__dot" aria-hidden="true" />
            Owner: {shopState.ownerPresent ? "Present" : "Away"}
          </button>
          <Notifications />
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  );
}
