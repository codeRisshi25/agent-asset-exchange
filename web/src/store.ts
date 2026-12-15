import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api, Draft, ExchangeEvent } from "./api";

/** Shared live state: event cursor, events, live draft and connection status. */

export const LIVE_DRAFT = "skyport-live";

type Conn = "connecting" | "online" | "offline";

interface State {
  conn: Conn;
  events: ExchangeEvent[];
  cursor: number;
  draft: Draft | null;
  draftError: string | null;
  catalogVersion: number;
  /** cursors of place_asset events observed live (not on first load) — these animate. */
  livePlacements: Map<string, number>;
  firstLoadDone: boolean;
}

let state: State = {
  conn: "connecting",
  events: [],
  cursor: 0,
  draft: null,
  draftError: null,
  catalogVersion: 0,
  livePlacements: new Map(),
  firstLoadDone: false,
};
const listeners = new Set<() => void>();

function set(patch: Partial<State>) {
  state = { ...state, ...patch };
  listeners.forEach((l) => l());
}

export function useLive<T>(select: (s: State) => T): T {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => select(state),
  );
}

async function refreshDraft() {
  try {
    const draft = await api.draft(LIVE_DRAFT);
    if (!state.draft || draft.revision !== state.draft.revision || draft !== state.draft) set({ draft, draftError: null });
  } catch (e: any) {
    set({ draftError: e.code === "draft_not_found" ? "The live draft has not been created yet." : e.message });
  }
}

let started = false;
let timer: number | undefined;

async function tick() {
  try {
    let more = true;
    let gotPublish = false;
    let gotPlace = false;
    const fresh: ExchangeEvent[] = [];
    const livePlacements = new Map(state.livePlacements);
    while (more) {
      const page = await api.events(state.cursor);
      const known = new Set(state.events.map((e) => e.cursor));
      for (const e of page.events) {
        if (known.has(e.cursor)) continue;
        fresh.push(e);
        if (e.tool === "publish_asset" && e.ok) gotPublish = true;
        if (e.tool === "place_asset" && e.ok && e.details.changed) {
          gotPlace = true;
          if (state.firstLoadDone) livePlacements.set(e.details.instance_id, e.cursor);
        }
      }
      state.cursor = page.cursor;
      more = page.events.length >= 200;
    }
    const wasOffline = state.conn !== "online";
    set({
      conn: "online",
      events: fresh.length ? [...state.events, ...fresh].slice(-400) : state.events,
      catalogVersion: gotPublish ? state.catalogVersion + 1 : state.catalogVersion,
      livePlacements,
    });
    if (gotPlace || wasOffline || !state.draft) await refreshDraft();
    if (!state.firstLoadDone) set({ firstLoadDone: true });
  } catch {
    set({ conn: "offline" });
  }
  timer = window.setTimeout(tick, 1000);
}

export function startLive() {
  if (started) return;
  started = true;
  tick();
}

export function stopLive() {
  if (timer) clearTimeout(timer);
  started = false;
}

/** Tiny async-data hook with stale-while-revalidate semantics. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  useEffect(() => {
    const n = ++seq.current;
    setLoading(true);
    fn().then(
      (d) => {
        if (n !== seq.current) return;
        setData(d);
        setError(null);
        setLoading(false);
      },
      (e) => {
        if (n !== seq.current) return;
        setError(e);
        setLoading(false);
      },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return { data, error, loading };
}
