export interface Point2D {
  x: number;
  y: number;
}

export interface TrackNode {
  id: string;
  title: string;
  artist: string;
  x: number;
  y: number;
  sphere_id: number;
}

export interface VibeSphere {
  id: number;
  cx: number;
  cy: number;
  radius: number;
  tint: string;
  track_count: number;
  top_tracks: Array<{ id: string; title: string; artist: string }>;
}

export interface FlightPathState {
  active: boolean;
  raw_points: Point2D[];
  waypoints: Point2D[];
  steps: number;
  step_idx: number;
}

export interface CandidateReceipt {
  id: string;
  title: string;
  artist: string;
  x: number;
  y: number;
  score: number;
  cosine: number;
  yt_rank: number;
  novelty: number;
  wildcard: boolean;
  chosen: boolean;
}

export interface RewardEvent {
  id: string;
  track_id: string;
  title: string;
  artist: string;
  reward: number;
  kind: "like" | "replay" | "full" | "skip_meh" | "skip_ick" | "nuclear";
  x: number;
  y: number;
  ts: number;
}

export interface NowPlayingState {
  track_id: string;
  title: string;
  artist: string;
  progress_ms: number;
  duration_ms: number;
  is_playing: boolean;
}

export interface EngineConfigSummary {
  seed_playlist: string;
  disliked_playlist: string;
  client_id: string;
  has_client_secret: boolean;
  redirect_uri: string;
}

export interface GalaxyPayload {
  tracks: TrackNode[];
  spheres: VibeSphere[];
  config: EngineConfigSummary;
}

export interface AtlasState {
  engine_state: "idle" | "running" | "reconnecting";
  now_playing: NowPlayingState | null;
  magnet_2d: Point2D;
  rocchio_pull_2d: Point2D | null;
  flight_path: FlightPathState;
  candidates: CandidateReceipt[];
  recent_events: RewardEvent[];
  last_reason: string;
  logs: string[];
}
