import { useCallback, useEffect, useRef, useState } from "react";
import { initialView, reduce, type EngineView } from "../lib/engineView";
import { parseEnvelope, routeBody, syncedSnapshot } from "./liveApi";
import type { EngineConfigInput } from "../ui/EngineDrawer";
import type { EngineSnapshot, GalaxyPayload } from "../types/galaxy";

const EMPTY_GALAXY: GalaxyPayload = {
  tracks: [],
  systems: [],
  config: {
    seed_playlist: "",
    disliked_playlist: "",
    client_id: "",
    has_client_secret: false,
    redirect_uri: "http://127.0.0.1:8888/callback",
  },
};

const MAX_BACKOFF_MS = 8000;

async function getJson<T>(url: string): Promise<T | null> {
  try {
    const res = await fetch(url);
    return res.ok ? ((await res.json()) as T) : null;
  } catch {
    return null;
  }
}

async function send(url: string, method: "POST" | "DELETE", body?: unknown): Promise<Response | null> {
  try {
    return await fetch(url, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    return null;
  }
}

/** The live backend (spec §6): REST for the galaxy/state + commands, /ws for engine events. */
export function useLiveEngine() {
  const [view, setView] = useState<EngineView>(() => initialView(EMPTY_GALAXY, { engine_state: "reconnecting" }));
  const viewRef = useRef(view);
  const commit = (v: EngineView) => {
    viewRef.current = v;
    setView(v);
  };

  /** Re-read the whole galaxy + state and start a fresh view (on each socket open, and after a rebuild). */
  const reload = useCallback(async () => {
    const [galaxy, state] = await Promise.all([
      getJson<GalaxyPayload>("/api/galaxy"),
      getJson<Partial<EngineSnapshot>>("/api/state"),
    ]);
    commit(initialView(galaxy ?? viewRef.current.galaxy, syncedSnapshot(state)));
  }, []);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retry: number | null = null;
    let backoff = 1000;
    let alive = true;

    const connect = () => {
      if (!alive) return;
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${window.location.host}/ws`);
      ws.onopen = () => {
        backoff = 1000;
        // connected: unfreeze now, even if the state fetch below is slow or fails
        if (viewRef.current.snapshot.engine_state === "reconnecting")
          commit(reduce(viewRef.current, { type: "state_snapshot", payload: { engine_state: "idle" } }, performance.now()));
        void reload();
      };
      ws.onmessage = (evt) => {
        const msg = typeof evt.data === "string" ? parseEnvelope(evt.data) : null;
        if (msg) commit(reduce(viewRef.current, msg, performance.now()));
      };
      ws.onclose = () => {
        if (!alive) return;
        commit(reduce(viewRef.current, { type: "state_snapshot", payload: { engine_state: "reconnecting" } }, performance.now()));
        retry = window.setTimeout(connect, backoff);
        backoff = Math.min(MAX_BACKOFF_MS, backoff * 2);
      };
    };

    connect();
    return () => {
      alive = false;
      if (retry !== null) window.clearTimeout(retry);
      ws?.close();
    };
  }, [reload]);

  const saveConfig = useCallback(async (cfg: EngineConfigInput) => {
    const res = await send("/api/config", "POST", cfg);
    if (!res?.ok) return;
    const data = (await res.json().catch(() => null)) as { config?: GalaxyPayload["config"] } | null;
    if (data?.config) {
      const v = viewRef.current;
      commit({ ...v, galaxy: { ...v.galaxy, config: data.config } });
    }
  }, []);

  return {
    view,
    saveConfig,
    start: useCallback(() => void send("/api/engine/start", "POST"), []),
    stop: useCallback(() => void send("/api/engine/stop", "POST"), []),
    setRoute: useCallback((system_ids: number[]) => void send("/api/flight-path", "POST", routeBody(system_ids)), []),
    clearRoute: useCallback(() => void send("/api/flight-path", "DELETE"), []),
    rebuild: useCallback(async () => {
      const res = await send("/api/galaxy/rebuild", "POST");
      if (res?.ok) await reload();
    }, [reload]),
  };
}
