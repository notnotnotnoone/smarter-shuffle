import type { EngineSnapshot, WsEnvelope } from "../types/galaxy";

const TYPES = new Set<WsEnvelope["type"]>([
  "state_snapshot",
  "playback_tick",
  "queue_decision",
  "reward_event",
  "planet_added",
  "log_line",
]);

/** Parse one /ws message; anything malformed or unknown is dropped (null). */
export function parseEnvelope(raw: string): WsEnvelope | null {
  let msg: unknown;
  try {
    msg = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!msg || typeof msg !== "object") return null;
  const { type, payload } = msg as { type?: unknown; payload?: unknown };
  if (typeof type !== "string" || !TYPES.has(type as WsEnvelope["type"])) return null;
  if (payload === undefined || payload === null) return null;
  return { type, payload } as WsEnvelope;
}

/** Body for POST /api/flight-path. */
export function routeBody(system_ids: number[]): { system_ids: number[] } {
  return { system_ids: [...system_ids] };
}

/** Snapshot to start from once the socket is open: the socket being up means we are not reconnecting. */
export function syncedSnapshot(state: Partial<EngineSnapshot> | null): Partial<EngineSnapshot> {
  return { ...(state ?? {}), engine_state: state?.engine_state ?? "idle" };
}
