import { describe, expect, it } from "vitest";
import { initialView, LIMITS, reduce } from "./engineView";
import type { GalaxyPayload, GalaxyTrack, QueueDecision, RewardEvent } from "../types/galaxy";

const t = (id: string, system_id = 0): GalaxyTrack => ({
  id, title: id, artist: "a", x: 0, y: 0, z: 0, system_id, orbit_r: 0.5, role: "planet",
});
const galaxy: GalaxyPayload = {
  tracks: [t("a"), t("b"), t("c"), t("d"), t("e"), t("f")],
  systems: [{ id: 0, star_track_id: "a", label: "a — a", hue_index: 0, x: 0, y: 0, z: 0, size: 2 }],
  config: { seed_playlist: "", disliked_playlist: "", client_id: "", has_client_secret: false, redirect_uri: "" },
};
const np = (track_id: string) => ({
  track_id, title: track_id, artist: "a", progress_ms: 0, duration_ms: 1000, is_playing: true,
});
const cand = (track_id: string) => ({ track_id, title: track_id, artist: "a", score: 0.5, cosine: 0.5, yt_rank: 1, novelty: 0 });
const decision = (chosen: string, id = "d1"): QueueDecision => ({
  id, ts: 1, candidates: ["b", "c", "d", "e", "f"].map(cand), chosen: { ...cand(chosen), wildcard: false }, reason_text: "",
});
const reward = (kind: RewardEvent["kind"], track_id = "b"): RewardEvent => ({
  id: `r-${kind}`, ts: 2, track_id, title: track_id, artist: "a", kind, reward: 1,
});

describe("reduce", () => {
  it("playback_tick sets now playing and records history on track change", () => {
    let v = initialView(galaxy);
    v = reduce(v, { type: "playback_tick", payload: np("a") }, 0);
    v = reduce(v, { type: "playback_tick", payload: { ...np("a"), progress_ms: 500 } }, 0);
    v = reduce(v, { type: "playback_tick", payload: np("b") }, 0);
    expect(v.snapshot.now_playing?.track_id).toBe("b");
    expect(v.history).toEqual(["a", "b"]);
  });

  it("queue_decision adds candidates and beam effects", () => {
    let v = reduce(initialView(galaxy), { type: "playback_tick", payload: np("a") }, 0);
    v = reduce(v, { type: "queue_decision", payload: decision("c") }, 10);
    expect(v.snapshot.last_decision?.id).toBe("d1");
    expect(v.decisions[0].id).toBe("d1");
    const cands = v.effects.find((e) => e.kind === "candidates");
    expect(cands?.track_ids).toEqual(["b", "c", "d", "e", "f"]);
    const beam = v.effects.find((e) => e.kind === "beam");
    expect(beam).toMatchObject({ from_track_id: "a", track_ids: ["c"], startedAt: 10 });
  });

  it("reward kinds map to push, pull and reject", () => {
    let v = initialView(galaxy);
    v = reduce(v, { type: "reward_event", payload: reward("skip_ick") }, 0);
    v = reduce(v, { type: "reward_event", payload: reward("skip_meh") }, 0);
    v = reduce(v, { type: "reward_event", payload: reward("like") }, 0);
    v = reduce(v, { type: "reward_event", payload: reward("replay") }, 0);
    v = reduce(v, { type: "reward_event", payload: reward("full") }, 0);
    expect(v.effects.map((e) => e.kind)).toEqual(["push", "push", "pull", "pull"]);
    expect(v.snapshot.recent_events[0].kind).toBe("full");
  });

  it("nuclear blacklists the track", () => {
    const v = reduce(initialView(galaxy), { type: "reward_event", payload: reward("nuclear", "c") }, 0);
    expect(v.snapshot.blacklist).toContain("c");
    expect(v.effects[0].kind).toBe("reject");
  });

  it("planet_added appends once and adds an effect", () => {
    let v = reduce(initialView(galaxy), { type: "planet_added", payload: t("new") }, 0);
    v = reduce(v, { type: "planet_added", payload: t("new") }, 0);
    expect(v.galaxy.tracks.filter((x) => x.id === "new")).toHaveLength(1);
    expect(v.effects.filter((e) => e.kind === "added")).toHaveLength(1);
  });

  it("log_line appends and state_snapshot merges", () => {
    let v = reduce(initialView(galaxy), { type: "log_line", payload: "hello" }, 0);
    v = reduce(v, { type: "state_snapshot", payload: { engine_state: "running" } }, 0);
    expect(v.snapshot.logs).toEqual(["hello"]);
    expect(v.snapshot.engine_state).toBe("running");
    expect(v.snapshot.blacklist).toEqual([]);
  });

  it("ignores unknown track ids in effects", () => {
    let v = reduce(initialView(galaxy), { type: "playback_tick", payload: np("a") }, 0);
    v = reduce(v, { type: "queue_decision", payload: decision("ghost") }, 0);
    v = reduce(v, { type: "reward_event", payload: reward("like", "ghost") }, 0);
    expect(v.decisions).toHaveLength(1);
    expect(v.snapshot.recent_events).toHaveLength(1);
    expect(v.effects.some((e) => e.kind === "beam")).toBe(false);
    expect(v.effects.some((e) => e.kind === "pull")).toBe(false);
  });

  it("caps lists", () => {
    let v = initialView(galaxy);
    for (let i = 0; i < 100; i++) {
      v = reduce(v, { type: "log_line", payload: `line ${i}` }, i);
      v = reduce(v, { type: "reward_event", payload: { ...reward("like"), id: `r${i}` } }, i);
      v = reduce(v, { type: "queue_decision", payload: decision("c", `d${i}`) }, i);
      v = reduce(v, { type: "playback_tick", payload: np(i % 2 ? "a" : "b") }, i);
    }
    expect(v.snapshot.logs).toHaveLength(LIMITS.logs);
    expect(v.snapshot.logs[LIMITS.logs - 1]).toBe("line 99");
    expect(v.snapshot.recent_events).toHaveLength(LIMITS.events);
    expect(v.snapshot.recent_events[0].id).toBe("r99");
    expect(v.decisions).toHaveLength(LIMITS.decisions);
    expect(v.history).toHaveLength(LIMITS.history);
    expect(v.effects.length).toBeLessThanOrEqual(LIMITS.effects);
  });
});

describe("re-sync keeps the decision log", () => {
  it("initialView seeds decisions from the snapshot's last_decision", () => {
    const v = initialView(galaxy, { last_decision: decision("c", "dx") });
    expect(v.decisions.map((d) => d.id)).toEqual(["dx"]);
  });

  it("state_snapshot with a new last_decision adds it to the log once", () => {
    let v = initialView(galaxy);
    v = reduce(v, { type: "state_snapshot", payload: { last_decision: decision("c", "dy") } }, 0);
    v = reduce(v, { type: "state_snapshot", payload: { last_decision: decision("c", "dy") } }, 1);
    expect(v.decisions.map((d) => d.id)).toEqual(["dy"]);
  });
});
