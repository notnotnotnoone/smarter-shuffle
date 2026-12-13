import { describe, expect, it } from "vitest";
import { parseEnvelope, routeBody, syncedSnapshot } from "./liveApi";

describe("parseEnvelope", () => {
  it("returns null for malformed JSON", () => {
    expect(parseEnvelope("{not json")).toBeNull();
  });

  it("returns null for an unknown type", () => {
    expect(parseEnvelope(JSON.stringify({ type: "mystery", payload: {} }))).toBeNull();
  });

  it("returns null when the payload is missing", () => {
    expect(parseEnvelope(JSON.stringify({ type: "queue_decision" }))).toBeNull();
  });

  it("returns null for non-object JSON", () => {
    expect(parseEnvelope("42")).toBeNull();
    expect(parseEnvelope("null")).toBeNull();
  });

  it.each([
    ["state_snapshot", { engine_state: "running" }],
    ["playback_tick", { track_id: "a", title: "T", artist: "A", progress_ms: 1, duration_ms: 2, is_playing: true }],
    ["queue_decision", { id: "d1" }],
    ["reward_event", { id: "e1" }],
    ["planet_added", { id: "t1" }],
    ["log_line", "hello"],
  ])("returns the envelope for %s", (type, payload) => {
    const raw = JSON.stringify({ type, payload });
    expect(parseEnvelope(raw)).toEqual({ type, payload });
  });
});

describe("routeBody", () => {
  it("wraps the system ids in order", () => {
    expect(routeBody([2, 0, 4])).toEqual({ system_ids: [2, 0, 4] });
  });
});

describe("syncedSnapshot", () => {
  it("is idle when the state fetch failed but the socket is open", () => {
    expect(syncedSnapshot(null)).toEqual({ engine_state: "idle" });
  });

  it("is idle when the server state has no engine_state", () => {
    expect(syncedSnapshot({ logs: ["a"] })).toEqual({ logs: ["a"], engine_state: "idle" });
  });

  it("keeps the server's engine_state", () => {
    expect(syncedSnapshot({ engine_state: "running" })).toEqual({ engine_state: "running" });
  });
});
