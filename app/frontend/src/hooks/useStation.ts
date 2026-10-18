import { useEffect, useRef, useState } from "react";
import {
  ackStationResults, getStationResults, getStations, putStationState, subscribeStation,
  type StationNotice, type StationStatePatch,
} from "../ipc";
import type { StationMode, StationResult } from "../types";

export const STATION_HEARTBEAT_MS = 20000;
const RECENT_RESULT_MS = 60000;

export type StationIds = { saleId?: string | null; receiptId?: string | null };

function statePatch(mode: StationMode, ids: StationIds): StationStatePatch {
  if (mode === "counter" && ids.saleId) return { mode, saleId: ids.saleId };
  if (mode === "receiving" && ids.receiptId) return { mode, receiptId: ids.receiptId };
  return { mode };
}

/** Tells the shop PC what this screen is waiting for from the phones, and hands
 *  each result a phone sends to `onResult` exactly once.
 *
 *  A result counts as handled only after `onResult` finishes without throwing; it
 *  is then acknowledged so the server stops keeping it. A callback that throws
 *  leaves the result queued and it is offered again on the next look. */
export function useStation(
  mode: StationMode,
  ids: StationIds,
  onResult?: (result: StationResult) => void | Promise<void>,
  options: { station?: string; onNotice?: (notice: StationNotice) => void } = {},
) {
  const station = options.station ?? "main";
  const [phones, setPhones] = useState(0);
  const [seenAt, setSeenAt] = useState(0);
  const [, setBeat] = useState(0);
  const current = useRef({ mode, ids });
  current.current = { mode, ids };
  const callback = useRef(onResult);
  callback.current = onResult;
  const noticeCallback = useRef(options.onNotice);
  noticeCallback.current = options.onNotice;
  const handledSeq = useRef(0);
  const ackedSeq = useRef(0);
  const handledScans = useRef(new Set<string>());
  const pulling = useRef(false);
  const again = useRef(false);
  const alive = useRef(true);

  const saleId = ids.saleId ?? "";
  const receiptId = ids.receiptId ?? "";

  // Report every change, and keep reporting so the PC is not read as gone.
  useEffect(() => {
    let cancelled = false;
    const report = () => {
      const { mode: m, ids: i } = current.current;
      putStationState(station, statePatch(m, i))
        .then((answer) => { if (!cancelled && typeof answer?.state?.phones === "number") setPhones(answer.state.phones); })
        .catch(() => { /* the next beat tries again */ });
    };
    report();
    const timer = setInterval(() => { report(); setBeat((n) => n + 1); }, STATION_HEARTBEAT_MS);
    return () => { cancelled = true; clearInterval(timer); };
  }, [station, mode, saleId, receiptId]);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      putStationState(station, { mode: "idle" }).catch(() => { /* it reads idle after 90 s anyway */ });
    };
  }, [station]);

  useEffect(() => {
    const pull = async () => {
      if (pulling.current) { again.current = true; return; }
      pulling.current = true;
      try {
        do {
          again.current = false;
          let batch;
          try { batch = await getStationResults(station, handledSeq.current); }
          catch { break; }
          // A restarted server counts from the start again.
          if (batch.latest < handledSeq.current) { handledSeq.current = 0; ackedSeq.current = 0; again.current = true; continue; }
          const queue = [...batch.results].sort((a, b) => a.seq - b.seq);
          for (const result of queue) {
            if (!alive.current) break;
            if (result.seq <= handledSeq.current) continue;
            const key = `${result.kind}:${result.scanId}`;
            if (!handledScans.current.has(key)) {
              try { await callback.current?.(result); }
              catch { break; }
              handledScans.current.add(key);
              if (alive.current) setSeenAt(Date.now());
            }
            handledSeq.current = result.seq;
          }
          if (handledSeq.current > ackedSeq.current) {
            try { await ackStationResults(station, handledSeq.current); ackedSeq.current = handledSeq.current; }
            catch { /* acknowledged with the next result; `after` already keeps it from coming twice */ }
          }
        } while (again.current && alive.current);
      } finally { pulling.current = false; }
    };

    const refreshPhones = () => {
      getStations()
        .then((all) => { const mine = all.find((s) => s.station === station); if (mine && alive.current) setPhones(mine.phones); })
        .catch(() => { /* the badge keeps its last answer */ });
    };

    const stop = subscribeStation(station, (notice) => {
      noticeCallback.current?.(notice);
      if (notice.type === "StateChanged") refreshPhones();
      else if (["ScanResult", "MatProgress", "Poll", "Reset"].includes(notice.type)) void pull();
    });
    void pull();
    return stop;
  }, [station]);

  const connected = phones > 0 || (seenAt > 0 && Date.now() - seenAt < RECENT_RESULT_MS);
  return { phones, connected };
}
