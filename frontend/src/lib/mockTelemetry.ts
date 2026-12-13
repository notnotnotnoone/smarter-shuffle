import { resamplePolyline } from "./geometry";
import type {
  AtlasState,
  CandidateReceipt,
  GalaxyPayload,
  Point2D,
  RewardEvent,
  TrackNode,
  VibeSphere,
} from "../types/atlas";

const SPHERE_SEEDS: Array<{
  cx: number;
  cy: number;
  radius: number;
  tint: string;
  tracks: Array<[string, string]>;
}> = [
  {
    cx: -0.56,
    cy: 0.42,
    radius: 0.30,
    tint: "#2e7bff", // Studio/0 deep blue (--spec-1)
    tracks: [
      ["Midnight City", "M83"],
      ["Nightcall", "Kavinsky"],
      ["Resonance", "HOME"],
      ["Sunset", "The Midnight"],
      ["A Real Hero", "College"],
      ["Tech Noir", "GUNSHIP"],
      ["Days of Thunder", "The Midnight"],
      ["Odyssey", "HOME"],
      ["Turbo Killer", "Carpenter Brut"],
    ],
  },
  {
    cx: 0.52,
    cy: 0.44,
    radius: 0.29,
    tint: "#18c9a8", // Studio/0 teal (--spec-4)
    tracks: [
      ["Holocene", "Bon Iver"],
      ["Motion Sickness", "Phoebe Bridgers"],
      ["Re: Stacks", "Bon Iver"],
      ["Myth", "Beach House"],
      ["Apocalypse", "Cigarettes After Sex"],
      ["Angeles", "Elliott Smith"],
      ["Space Song", "Beach House"],
      ["Skinny Love", "Bon Iver"],
      ["Cherry Wine", "Hozier"],
    ],
  },
  {
    cx: 0.04,
    cy: -0.04,
    radius: 0.27,
    tint: "#3ba8ff", // Studio/0 sky (--spec-2)
    tracks: [
      ["Nights", "Frank Ocean"],
      ["Redbone", "Childish Gambino"],
      ["Pink + White", "Frank Ocean"],
      ["EARFQUAKE", "Tyler, The Creator"],
      ["Them Changes", "Thundercat"],
      ["See You Again", "Tyler, The Creator"],
      ["Self Control", "Frank Ocean"],
      ["Get You", "Daniel Caesar"],
      ["Ivy", "Frank Ocean"],
    ],
  },
  {
    cx: -0.46,
    cy: -0.48,
    radius: 0.28,
    tint: "#ff9f2e", // Studio/0 orange (--spec-8)
    tracks: [
      ["Windowlicker", "Aphex Twin"],
      ["Breathe", "The Prodigy"],
      ["Genesis", "Justice"],
      ["D.A.N.C.E.", "Justice"],
      ["Archangel", "Burial"],
      ["Tondo", "Disclosure"],
      ["Glue", "Bicep"],
      ["Apricots", "Bicep"],
      ["Xtal", "Aphex Twin"],
    ],
  },
  {
    cx: 0.54,
    cy: -0.44,
    radius: 0.28,
    tint: "#3ed46b", // Studio/0 leaf green (--spec-5)
    tracks: [
      ["Let It Happen", "Tame Impala"],
      ["The Less I Know The Better", "Tame Impala"],
      ["Borderline", "Tame Impala"],
      ["Feels Like We Only Go Backwards", "Tame Impala"],
      ["Chamber of Reflection", "Mac DeMarco"],
      ["Freaking Out the Neighborhood", "Mac DeMarco"],
      ["Show Me How", "Men I Trust"],
      ["Numb", "Men I Trust"],
      ["Eventually", "Tame Impala"],
    ],
  },
];

function seededNoise(i: number, salt: number): number {
  const x = Math.sin(i * 12.9898 + salt * 78.233) * 43758.5453;
  return x - Math.floor(x);
}

export function buildMockGalaxy(): GalaxyPayload {
  const tracks: TrackNode[] = [];
  const spheres: VibeSphere[] = [];

  SPHERE_SEEDS.forEach((seed, sIdx) => {
    const sphereTracks: Array<{ id: string; title: string; artist: string }> = [];
    seed.tracks.forEach(([title, artist], tIdx) => {
      const angle = (tIdx / seed.tracks.length) * Math.PI * 2 + seededNoise(tIdx, sIdx + 1) * 0.6;
      const dist = (0.22 + seededNoise(tIdx, sIdx + 7) * 0.65) * seed.radius;
      const id = `mock_${sIdx}_${tIdx}`;
      tracks.push({
        id,
        title,
        artist,
        x: seed.cx + Math.cos(angle) * dist,
        y: seed.cy + Math.sin(angle) * dist,
        sphere_id: sIdx,
      });
      sphereTracks.push({ id, title, artist });
    });

    spheres.push({
      id: sIdx,
      cx: seed.cx,
      cy: seed.cy,
      radius: seed.radius,
      tint: seed.tint,
      track_count: sphereTracks.length,
      top_tracks: sphereTracks.slice(0, 5),
    });
  });

  return {
    tracks,
    spheres,
    config: {
      seed_playlist: "37i9dQZF1DXcBWIGoYBM5M",
      disliked_playlist: "disliked_songs_demo",
      client_id: "demo_client_id",
      has_client_secret: true,
      redirect_uri: "http://127.0.0.1:8888/callback",
    },
  };
}

export function computeMockCandidates(
  target: Point2D,
  tracks: TrackNode[],
  wildcard = false,
): CandidateReceipt[] {
  const ranked = tracks
    .map((t, idx) => {
      const dist = Math.hypot(t.x - target.x, t.y - target.y);
      const cosine = Math.max(0.18, Math.min(0.98, 1 - dist * 0.85));
      const ytRank = Math.max(0.25, 0.92 - (idx % 7) * 0.09);
      const novelty = 0.35 + seededNoise(idx, Math.round(target.x * 100)) * 0.55;
      const score = 0.6 * cosine + 0.3 * ytRank + 0.1 * novelty;
      return {
        id: t.id,
        title: t.title,
        artist: t.artist,
        x: t.x,
        y: t.y,
        score,
        cosine,
        yt_rank: ytRank,
        novelty,
        wildcard: false,
        chosen: false,
      };
    })
    .sort((a, b) => b.score - a.score);

  const top5 = ranked.slice(0, 5);
  if (top5.length > 0) {
    const pickIdx = wildcard && top5.length >= 4 ? 3 : 0;
    top5[pickIdx] = { ...top5[pickIdx], chosen: true, wildcard };
  }
  return top5;
}

export function buildDemoFlightPath(steps = 6): { raw: Point2D[]; waypoints: Point2D[] } {
  const raw: Point2D[] = [
    { x: -0.56, y: 0.42 },
    { x: -0.28, y: 0.20 },
    { x: 0.04, y: -0.04 },
    { x: 0.30, y: -0.22 },
    { x: 0.54, y: -0.44 },
  ];
  return { raw, waypoints: resamplePolyline(raw, steps) };
}

export function buildInitialMockState(galaxy: GalaxyPayload): AtlasState {
  const { raw, waypoints } = buildDemoFlightPath(6);
  const magnet = { x: -0.22, y: 0.16 };
  const candidates = computeMockCandidates(waypoints[1], galaxy.tracks, false);
  const chosen = candidates.find((c) => c.chosen);

  const recentEvents: RewardEvent[] = [
    {
      id: "ev_1",
      track_id: "mock_0_0",
      title: "Midnight City",
      artist: "M83",
      reward: 2.5,
      kind: "like",
      x: -0.52,
      y: 0.44,
      ts: Date.now() - 45_000,
    },
    {
      id: "ev_2",
      track_id: "mock_2_0",
      title: "Nights",
      artist: "Frank Ocean",
      reward: 1.0,
      kind: "full",
      x: 0.05,
      y: -0.02,
      ts: Date.now() - 190_000,
    },
    {
      id: "ev_3",
      track_id: "mock_3_1",
      title: "Breathe",
      artist: "The Prodigy",
      reward: -1.0,
      kind: "skip_ick",
      x: -0.42,
      y: -0.50,
      ts: Date.now() - 320_000,
    },
  ];

  return {
    engine_state: "running",
    now_playing: {
      track_id: "mock_0_1",
      title: "Nightcall",
      artist: "Kavinsky",
      progress_ms: 102_000,
      duration_ms: 258_000,
      is_playing: true,
    },
    magnet_2d: magnet,
    rocchio_pull_2d: { x: -0.45, y: 0.36 },
    flight_path: {
      active: true,
      raw_points: raw,
      waypoints,
      steps: 6,
      step_idx: 1,
    },
    candidates,
    recent_events: recentEvents,
    last_reason: chosen
      ? `Next: ${chosen.title} — Leash step 02/06 (70%) + Like pull from Midnight City (cos ${chosen.cosine.toFixed(2)}).`
      : "",
    logs: [
      "[PLAYGROUND] Mock acoustic galaxy loaded (45 tracks, 5 spheres).",
      "[LEASH] Active 6-step trajectory from S01 ──► S03 ──► S05.",
      "[PHONE] Detected +2.5 Like on Midnight City.",
    ],
  };
}
