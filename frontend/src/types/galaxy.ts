// Data contract shared by /playground (mock) and / (live backend). Spec §6 + §11.

export type TrackRole = "star" | "planet" | "belt" | "comet";

export interface GalaxyTrack {
  id: string;
  title: string;
  artist: string;
  x: number;
  y: number;
  z: number;
  system_id: number;
  /** Cosine distance to the system's star, normalized per system to [0, 1]. */
  orbit_r: number;
  role: TrackRole;
  comet_systems?: [number, number];
}

export interface GalaxySystem {
  id: number;
  star_track_id: string;
  label: string;
  hue_index: number;
  x: number;
  y: number;
  z: number;
  size: number;
}

export interface EngineConfigSummary {
  seed_playlist: string;
  disliked_playlist: string;
  client_id: string;
  has_client_secret: boolean;
  redirect_uri: string;
}

export interface GalaxyPayload {
  tracks: GalaxyTrack[];
  systems: GalaxySystem[];
  config: EngineConfigSummary;
}

export type RewardKind = "full" | "skip_meh" | "skip_ick" | "replay" | "like" | "nuclear";

export interface Candidate {
  track_id: string;
  title: string;
  artist: string;
  score: number;
  cosine: number;
  yt_rank: number;
  novelty: number;
}

export interface QueueDecision {
  id: string;
  ts: number;
  /** Top 5 ranked candidates. A wildcard `chosen` is not among them. */
  candidates: Candidate[];
  chosen: Candidate & { wildcard: boolean };
  reason_text: string;
}

export interface RewardEvent {
  id: string;
  ts: number;
  track_id: string;
  title: string;
  artist: string;
  kind: RewardKind;
  reward: number;
  at_ms?: number;
}

export interface NowPlaying {
  track_id: string;
  title: string;
  artist: string;
  progress_ms: number;
  duration_ms: number;
  is_playing: boolean;
}

export interface RouteState {
  active: boolean;
  system_ids: number[];
  step_idx: number;
}

export type EngineStatus = "idle" | "running" | "reconnecting";

export interface EngineSnapshot {
  engine_state: EngineStatus;
  now_playing: NowPlaying | null;
  route: RouteState;
  last_decision: QueueDecision | null;
  recent_events: RewardEvent[];
  blacklist: string[];
  logs: string[];
}

export type WsEnvelope =
  | { type: "state_snapshot"; payload: Partial<EngineSnapshot> }
  | { type: "playback_tick"; payload: NowPlaying }
  | { type: "queue_decision"; payload: QueueDecision }
  | { type: "reward_event"; payload: RewardEvent }
  | { type: "planet_added"; payload: GalaxyTrack }
  | { type: "log_line"; payload: string };
