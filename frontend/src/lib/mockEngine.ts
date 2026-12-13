import { mulberry32 } from "./rng";
import type { EngineView } from "./engineView";
import type {
  Candidate,
  EngineStatus,
  GalaxyPayload,
  GalaxyTrack,
  RewardEvent,
  RewardKind,
  WsEnvelope,
} from "../types/galaxy";

export type MockAction =
  | { t: "decide"; wildcard?: boolean }
  | { t: "play" }
  | { t: "skip"; early: boolean }
  | { t: "replay" }
  | { t: "like" }
  | { t: "dislike" }
  | { t: "hop" }
  | { t: "new_planet" }
  | { t: "route"; system_ids: number[] }
  | { t: "clear_route" }
  | { t: "status"; status: EngineStatus };

const REWARD: Record<RewardKind, number> = {
  full: 1, skip_ick: -1, skip_meh: -0.3, replay: 2.5, like: 2.5, nuclear: -2.5,
};

/** Simulates the engine: turns playground actions into the same envelopes the live backend sends. */
export function createMockEngine(_galaxy: GalaxyPayload, seed: number) {
  const rand = mulberry32(seed);
  let n = 0;
  let hopNext = false;
  let pendingNew: GalaxyTrack | null = null;
  const session = Math.floor(Math.random() * 1e9).toString(36);
  const uid = (p: string) => `${p}-${seed}-${session}-${++n}`;

  const playable = (v: EngineView) => {
    const black = new Set(v.snapshot.blacklist);
    return v.galaxy.tracks.filter((t) => (t.role === "planet" || t.role === "star") && !black.has(t.id) && t.system_id >= 0);
  };
  const current = (v: EngineView) => v.galaxy.tracks.find((t) => t.id === v.snapshot.now_playing?.track_id) ?? null;
  const toCandidate = (t: GalaxyTrack, score: number): Candidate => ({
    track_id: t.id, title: t.title, artist: t.artist, score,
    cosine: Math.min(0.99, score + 0.05 + rand() * 0.04), yt_rank: 1 + Math.floor(rand() * 40), novelty: rand() * 0.6,
  });

  const reward = (v: EngineView, kind: RewardKind, at_ms?: number): WsEnvelope[] => {
    const np = v.snapshot.now_playing;
    if (!np) return [];
    const ev: RewardEvent = {
      id: uid("r"), ts: Date.now(), track_id: np.track_id, title: np.title, artist: np.artist,
      kind, reward: REWARD[kind], at_ms,
    };
    return [{ type: "reward_event", payload: ev }];
  };

  const decide = (v: EngineView, wildcard: boolean): WsEnvelope[] => {
    const pool = playable(v);
    if (pool.length === 0) return [];
    const cur = current(v);
    const systems = [...new Set(pool.map((t) => t.system_id))];
    let sys = cur?.system_id ?? systems[Math.floor(rand() * systems.length)];
    if (hopNext && systems.length > 1) {
      const others = systems.filter((s) => s !== sys);
      sys = others[Math.floor(rand() * others.length)];
      hopNext = false;
    }
    let near = pool.filter((t) => t.system_id === sys && t.id !== cur?.id);
    if (near.length < 5) near = pool.filter((t) => t.id !== cur?.id);
    const ref = cur?.orbit_r ?? 0.5;
    const ranked = [...near].sort((a, b) => Math.abs(a.orbit_r - ref) - Math.abs(b.orbit_r - ref) + (rand() - 0.5) * 0.3);
    const top = ranked.slice(0, 5);
    let score = 0.93 - rand() * 0.04;
    const candidates = top.map((t) => toCandidate(t, (score -= 0.03 + rand() * 0.04) + 0.07));

    let chosen: Candidate & { wildcard: boolean };
    if (pendingNew) {
      chosen = { ...toCandidate(pendingNew, 0.81), wildcard: false };
      pendingNew = null;
    } else if (wildcard) {
      const far = pool.filter((t) => t.system_id !== sys && !top.includes(t));
      const pickFrom = far.length ? far : pool.filter((t) => !top.includes(t));
      chosen = { ...toCandidate(pickFrom[Math.floor(rand() * pickFrom.length)], 0.42), wildcard: true };
    } else {
      chosen = { ...candidates[rand() < 0.8 ? 0 : 1], wildcard: false };
    }
    return [{
      type: "queue_decision",
      payload: { id: uid("d"), ts: Date.now(), candidates, chosen, reason_text: wildcard ? "exploring" : "closest to your taste" },
    }];
  };

  const play = (v: EngineView): WsEnvelope[] => {
    const chosenId = v.snapshot.last_decision?.chosen.track_id;
    const pool = playable(v);
    let track = pool.find((t) => t.id === chosenId && t.id !== v.snapshot.now_playing?.track_id);
    if (!track) {
      const stars = pool.filter((t) => t.role === "star");
      track = (stars.length ? stars : pool)[Math.floor(rand() * (stars.length || pool.length))];
    }
    if (!track) return [];
    const out: WsEnvelope[] = [{
      type: "playback_tick",
      payload: {
        track_id: track.id, title: track.title, artist: track.artist,
        progress_ms: 0, duration_ms: 170000 + Math.floor(rand() * 90000), is_playing: true,
      },
    }];
    const route = v.snapshot.route;
    if (route.active) {
      const step = route.step_idx + 1;
      out.push({
        type: "state_snapshot",
        payload: { route: step >= route.system_ids.length ? { active: false, system_ids: [], step_idx: 0 } : { ...route, step_idx: step } },
      });
    }
    return out;
  };

  return {
    run(action: MockAction, view: EngineView): WsEnvelope[] {
      switch (action.t) {
        case "decide":
          return decide(view, !!action.wildcard);
        case "play":
          return play(view);
        case "skip":
          return action.early
            ? reward(view, "skip_ick", 3000 + Math.floor(rand() * 12000))
            : reward(view, "skip_meh", 20000 + Math.floor(rand() * 40000));
        case "replay":
          return reward(view, "replay");
        case "like":
          return reward(view, "like");
        case "dislike":
          return reward(view, "nuclear");
        case "hop":
          hopNext = true;
          return [{ type: "log_line", payload: "drifting toward another system" }];
        case "new_planet": {
          const cur = current(view);
          const sys = cur?.system_id ?? view.galaxy.systems[0]?.id;
          if (sys === undefined) return [];
          const track: GalaxyTrack = {
            id: uid("new"), title: `Fresh Find ${n}`, artist: "New Artist",
            x: 0, y: 0, z: 0, system_id: sys, orbit_r: 0.3 + rand() * 0.6, role: "planet",
          };
          pendingNew = track;
          const added: WsEnvelope = { type: "planet_added", payload: track };
          return [added, ...decide({ ...view, galaxy: { ...view.galaxy, tracks: [...view.galaxy.tracks, track] } }, false)];
        }
        case "route":
          return [{ type: "state_snapshot", payload: { route: { active: true, system_ids: action.system_ids, step_idx: 0 } } }];
        case "clear_route":
          return [{ type: "state_snapshot", payload: { route: { active: false, system_ids: [], step_idx: 0 } } }];
        case "status":
          return [{ type: "state_snapshot", payload: { engine_state: action.status } }];
      }
    },
  };
}

/** A scripted ~60 s session for hands-free demo recording (spec §9). */
export const DEMO_SCRIPT: Array<{ atMs: number; action: MockAction }> = [
  { atMs: 0, action: { t: "status", status: "running" } },
  { atMs: 500, action: { t: "play" } },
  { atMs: 2500, action: { t: "decide" } },
  { atMs: 6000, action: { t: "play" } },
  { atMs: 9000, action: { t: "like" } },
  { atMs: 11000, action: { t: "decide" } },
  { atMs: 15000, action: { t: "play" } },
  { atMs: 17000, action: { t: "skip", early: true } },
  { atMs: 19000, action: { t: "decide" } },
  { atMs: 23000, action: { t: "play" } },
  { atMs: 26000, action: { t: "replay" } },
  { atMs: 28000, action: { t: "hop" } },
  { atMs: 29000, action: { t: "decide" } },
  { atMs: 33000, action: { t: "play" } },
  { atMs: 36000, action: { t: "decide", wildcard: true } },
  { atMs: 40000, action: { t: "play" } },
  { atMs: 43000, action: { t: "dislike" } },
  { atMs: 45000, action: { t: "decide" } },
  { atMs: 49000, action: { t: "play" } },
  { atMs: 51000, action: { t: "new_planet" } },
  { atMs: 55000, action: { t: "play" } },
  { atMs: 58000, action: { t: "skip", early: false } },
  { atMs: 60000, action: { t: "decide" } },
];
