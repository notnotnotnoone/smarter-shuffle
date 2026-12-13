import { useCallback, useEffect, useRef, useState } from "react";
import type { EngineConfigInput } from "../components/EngineDrawer";
import type { PulseEffect } from "../components/TasteMapCanvas";
import type { AtlasState, GalaxyPayload, Point2D, RewardEvent } from "../types/atlas";

const EMPTY_GALAXY: GalaxyPayload = {
  tracks: [],
  spheres: [],
  config: {
    seed_playlist: "",
    disliked_playlist: "",
    client_id: "",
    has_client_secret: false,
    redirect_uri: "http://127.0.0.1:8888/callback",
  },
};

const EMPTY_STATE: AtlasState = {
  engine_state: "idle",
  now_playing: null,
  magnet_2d: { x: 0, y: 0 },
  rocchio_pull_2d: null,
  flight_path: { active: false, raw_points: [], waypoints: [], steps: 6, step_idx: 0 },
  candidates: [],
  recent_events: [],
  last_reason: "",
  logs: [],
};

export function useAtlasSocket() {
  const [galaxy, setGalaxy] = useState<GalaxyPayload>(EMPTY_GALAXY);
  const [state, setState] = useState<AtlasState>(EMPTY_STATE);
  const [activePulse, setActivePulse] = useState<PulseEffect | null>(null);
  const backoffRef = useRef(1000);

  const fetchInitial = useCallback(async () => {
    try {
      const [gRes, sRes] = await Promise.all([fetch("/api/galaxy"), fetch("/api/state")]);
      if (gRes.ok) setGalaxy(await gRes.json());
      if (sRes.ok) setState(await sRes.json());
    } catch {
      // Server may not be up yet
    }
  }, []);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retryTimer: number | null = null;
    let alive = true;

    const connect = () => {
      if (!alive) return;
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${window.location.host}/ws`);

      ws.onopen = () => {
        backoffRef.current = 1000;
        fetchInitial();
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "state_snapshot" && msg.payload) {
            setState((prev) => ({ ...prev, ...msg.payload }));
          } else if (msg.type === "reward_event" && msg.payload) {
            const ev = msg.payload as RewardEvent;
            if (ev.kind === "like" || ev.kind === "replay" || ev.kind === "nuclear") {
              setActivePulse({
                id: ev.id,
                x: ev.x,
                y: ev.y,
                kind: ev.kind,
                startedAt: performance.now(),
              });
            }
            setState((prev) => ({
              ...prev,
              recent_events: [ev, ...prev.recent_events].slice(0, 8),
            }));
          } else if (msg.type === "log_line" && typeof msg.payload === "string") {
            setState((prev) => ({ ...prev, logs: [...prev.logs, msg.payload].slice(-40) }));
          }
        } catch {
          // Ignore malformed message
        }
      };

      ws.onclose = () => {
        if (!alive) return;
        setState((prev) => ({ ...prev, engine_state: "reconnecting" }));
        const delay = backoffRef.current;
        backoffRef.current = Math.min(8000, backoffRef.current * 2);
        retryTimer = window.setTimeout(connect, delay);
      };
    };

    fetchInitial();
    connect();

    return () => {
      alive = false;
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, [fetchInitial]);

  const saveConfig = async (cfg: EngineConfigInput) => {
    const res = await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cfg),
    });
    if (res.ok) {
      const updated = await res.json();
      setGalaxy((prev) => ({ ...prev, config: updated.config ?? prev.config }));
    }
  };

  const startEngine = async () => {
    await fetch("/api/engine/start", { method: "POST" });
  };

  const stopEngine = async () => {
    await fetch("/api/engine/stop", { method: "POST" });
  };

  const commitFlightPath = async (rawPoints: Point2D[], steps: number) => {
    const res = await fetch("/api/flight-path", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ points: rawPoints, steps }),
    });
    if (res.ok) {
      const data = await res.json();
      if (data.flight_path) {
        setState((prev) => ({ ...prev, flight_path: data.flight_path }));
      }
    }
  };

  const clearFlightPath = async () => {
    const res = await fetch("/api/flight-path", { method: "DELETE" });
    if (res.ok) {
      const data = await res.json();
      if (data.flight_path) {
        setState((prev) => ({ ...prev, flight_path: data.flight_path }));
      }
    }
  };

  return {
    galaxy,
    state,
    activePulse,
    saveConfig,
    startEngine,
    stopEngine,
    commitFlightPath,
    clearFlightPath,
  };
}
