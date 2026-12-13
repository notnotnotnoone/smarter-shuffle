import type {
  EngineSnapshot,
  GalaxyPayload,
  QueueDecision,
  RewardEvent,
  WsEnvelope,
} from "../types/galaxy";

export interface SceneEffect {
  id: string;
  kind: "candidates" | "beam" | "push" | "pull" | "reject" | "added";
  track_ids: string[];
  from_track_id?: string;
  startedAt: number;
}

export interface EngineView {
  galaxy: GalaxyPayload;
  snapshot: EngineSnapshot;
  /** Track ids played this session, oldest first. */
  history: string[];
  /** Newest first. */
  decisions: QueueDecision[];
  effects: SceneEffect[];
}

export const LIMITS = { logs: 50, events: 20, decisions: 20, history: 12, effects: 8 };

export const EMPTY_SNAPSHOT: EngineSnapshot = {
  engine_state: "idle",
  now_playing: null,
  route: { active: false, system_ids: [], step_idx: 0 },
  last_decision: null,
  recent_events: [],
  blacklist: [],
  logs: [],
};

export function initialView(galaxy: GalaxyPayload, snapshot: Partial<EngineSnapshot> = {}): EngineView {
  const decisions = snapshot.last_decision ? [snapshot.last_decision] : [];
  return { galaxy, snapshot: { ...EMPTY_SNAPSHOT, ...snapshot }, history: [], decisions, effects: [] };
}

const REWARD_EFFECT: Record<RewardEvent["kind"], SceneEffect["kind"] | null> = {
  full: null,
  skip_ick: "push",
  skip_meh: "push",
  like: "pull",
  replay: "pull",
  nuclear: "reject",
};

/** Add effects whose tracks exist in the galaxy; drop unknown ids; keep the newest LIMITS.effects. */
function withEffects(view: EngineView, add: SceneEffect[]): SceneEffect[] {
  const known = new Set(view.galaxy.tracks.map((t) => t.id));
  const ok = add
    .map((e) => ({ ...e, track_ids: e.track_ids.filter((id) => known.has(id)) }))
    .filter((e) => e.track_ids.length > 0 && (e.from_track_id === undefined || known.has(e.from_track_id)));
  return [...view.effects, ...ok].slice(-LIMITS.effects);
}

export function reduce(view: EngineView, msg: WsEnvelope, now: number): EngineView {
  const snap = view.snapshot;
  switch (msg.type) {
    case "state_snapshot": {
      // a pick the log hasn't seen (e.g. made while we were disconnected) joins the log
      const d = msg.payload.last_decision;
      const decisions =
        d && !view.decisions.some((x) => x.id === d.id) ? [d, ...view.decisions].slice(0, LIMITS.decisions) : view.decisions;
      return { ...view, snapshot: { ...snap, ...msg.payload }, decisions };
    }

    case "playback_tick": {
      const changed = snap.now_playing?.track_id !== msg.payload.track_id;
      return {
        ...view,
        snapshot: { ...snap, now_playing: msg.payload },
        history: changed ? [...view.history, msg.payload.track_id].slice(-LIMITS.history) : view.history,
      };
    }

    case "queue_decision": {
      const d = msg.payload;
      const effects: SceneEffect[] = [
        { id: `${d.id}-cands`, kind: "candidates", track_ids: d.candidates.map((c) => c.track_id), startedAt: now },
      ];
      if (snap.now_playing) {
        effects.push({
          id: `${d.id}-beam`, kind: "beam", track_ids: [d.chosen.track_id],
          from_track_id: snap.now_playing.track_id, startedAt: now,
        });
      }
      return {
        ...view,
        snapshot: { ...snap, last_decision: d },
        decisions: [d, ...view.decisions].slice(0, LIMITS.decisions),
        effects: withEffects(view, effects),
      };
    }

    case "reward_event": {
      const ev = msg.payload;
      const kind = REWARD_EFFECT[ev.kind];
      const blacklist =
        ev.kind === "nuclear" && !snap.blacklist.includes(ev.track_id) ? [...snap.blacklist, ev.track_id] : snap.blacklist;
      return {
        ...view,
        snapshot: { ...snap, blacklist, recent_events: [ev, ...snap.recent_events].slice(0, LIMITS.events) },
        effects: kind ? withEffects(view, [{ id: ev.id, kind, track_ids: [ev.track_id], startedAt: now }]) : view.effects,
      };
    }

    case "planet_added": {
      if (view.galaxy.tracks.some((t) => t.id === msg.payload.id)) return view;
      const next = { ...view, galaxy: { ...view.galaxy, tracks: [...view.galaxy.tracks, msg.payload] } };
      return {
        ...next,
        effects: withEffects(next, [{ id: `add-${msg.payload.id}`, kind: "added", track_ids: [msg.payload.id], startedAt: now }]),
      };
    }

    case "log_line":
      return { ...view, snapshot: { ...snap, logs: [...snap.logs, msg.payload].slice(-LIMITS.logs) } };
  }
}
