import { useEffect, useRef, useState } from "react";
import { runQuery } from "../ipc";

type Note = { id: string; kind: string; severity: string; title: string; detail: string };

// Standing-awareness tray (Information Architecture: the pharmacist's "don't
// forget" surface). Presentation only — the backend decides what is worth
// surfacing (notifications.list). Polls quietly so the counter is never nagged.
export function Notifications() {
  const [notes, setNotes] = useState<Note[]>([]);
  const [open, setOpen] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    const load = async () => {
      try {
        const r = await runQuery<Note[]>({ name: "notifications.list", params: {} });
        setNotes(r.data);
      } catch {
        /* backend not ready yet — stay quiet */
      }
    };
    load();
    timer.current = window.setInterval(load, 4000);
    return () => window.clearInterval(timer.current);
  }, []);

  const warn = notes.some((n) => n.severity === "warning");

  return (
    <div className="notif">
      <button
        className={"notif__btn" + (warn ? " notif__btn--warn" : "")}
        onClick={() => setOpen((v) => !v)}
        title="Attention"
      >
        <span className="notif__dot">{warn ? "▲" : "●"}</span>
        Attention
        {notes.length > 0 && <span className="notif__badge">{notes.length}</span>}
      </button>
      {open && (
        <div className="notif__panel">
          <div className="notif__head">Attention</div>
          {notes.length === 0 ? (
            <div className="notif__empty">Nothing urgent right now.</div>
          ) : (
            notes.map((n) => (
              <div key={n.id} className={"notif__item notif__item--" + n.severity}>
                <b>{n.title}</b>
                <span>{n.detail}</span>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
