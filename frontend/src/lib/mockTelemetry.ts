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

interface ClusterSeed {
  cx: number;
  cy: number;
  radius: number;
  count: number;
  tint: string;
  coreTracks: Array<[string, string]>;
  extraArtists: string[];
  extraWords: string[];
}

// 6 organically sized, well-separated clusters across a wider [-1.45, +1.45] x [-1.05, +1.05] world
const CLUSTER_SEEDS: ClusterSeed[] = [
  {
    cx: -0.92,
    cy: 0.52,
    radius: 0.32,
    count: 46,
    tint: "#2e7bff", // deep blue
    coreTracks: [
      ["Midnight City", "M83"],
      ["Nightcall", "Kavinsky"],
      ["Resonance", "HOME"],
      ["Sunset", "The Midnight"],
      ["A Real Hero", "College"],
      ["Tech Noir", "GUNSHIP"],
      ["Odyssey", "HOME"],
      ["Turbo Killer", "Carpenter Brut"],
      ["Veridis Quo", "Daft Punk"],
      ["Something About Us", "Daft Punk"],
    ],
    extraArtists: ["Timecop1983", "FM-84", "Chromatics", "Kavinsky", "Com Truise", "Daft Punk", "M83"],
    extraWords: ["Neon", "Drive", "VHS", "Horizon", "Pulse", "Afterglow", "Chrome", "Static", "Mirage", "Velvet"],
  },
  {
    cx: 0.78,
    cy: 0.58,
    radius: 0.28,
    count: 34,
    tint: "#18c9a8", // teal
    coreTracks: [
      ["Holocene", "Bon Iver"],
      ["Motion Sickness", "Phoebe Bridgers"],
      ["Space Song", "Beach House"],
      ["Myth", "Beach House"],
      ["Apocalypse", "Cigarettes After Sex"],
      ["Angeles", "Elliott Smith"],
      ["Cherry Wine", "Hozier"],
      ["Re: Stacks", "Bon Iver"],
    ],
    extraArtists: ["Bon Iver", "Phoebe Bridgers", "Beach House", "Sufjan Stevens", "Fleet Foxes", "Big Thief"],
    extraWords: ["Cedar", "Winter", "Porch", "Glass", "Hollow", "Paper", "Creek", "Moth", "Linen", "Drift"],
  },
  {
    cx: -0.06,
    cy: -0.06,
    radius: 0.35,
    count: 54,
    tint: "#3ba8ff", // sky
    coreTracks: [
      ["Nights", "Frank Ocean"],
      ["Redbone", "Childish Gambino"],
      ["Pink + White", "Frank Ocean"],
      ["EARFQUAKE", "Tyler, The Creator"],
      ["Them Changes", "Thundercat"],
      ["Self Control", "Frank Ocean"],
      ["Get You", "Daniel Caesar"],
      ["See You Again", "Tyler, The Creator"],
      ["3005", "Childish Gambino"],
    ],
    extraArtists: ["Frank Ocean", "Tyler, The Creator", "Steve Lacy", "SZA", "Kali Uchis", "Blood Orange", "Solange"],
    extraWords: ["Velour", "Peach", "Sunday", "Solstice", "Golden", "Subway", "Breeze", "Satin", "Dusk", "Bloom"],
  },
  {
    cx: -0.84,
    cy: -0.62,
    radius: 0.24,
    count: 24,
    tint: "#ff9f2e", // orange
    coreTracks: [
      ["Windowlicker", "Aphex Twin"],
      ["Genesis", "Justice"],
      ["Archangel", "Burial"],
      ["Glue", "Bicep"],
      ["Apricots", "Bicep"],
      ["D.A.N.C.E.", "Justice"],
      ["Xtal", "Aphex Twin"],
    ],
    extraArtists: ["Aphex Twin", "Bicep", "Four Tet", "Fred again..", "Overmono", "Floating Points", "Burial"],
    extraWords: ["Sub", "Break", "Klang", "Loop", "Acid", "Circuit", "Wire", "Ghost", "Valve", "Phase"],
  },
  {
    cx: 0.86,
    cy: -0.52,
    radius: 0.29,
    count: 38,
    tint: "#3ed46b", // emerald
    coreTracks: [
      ["Let It Happen", "Tame Impala"],
      ["Borderline", "Tame Impala"],
      ["Chamber of Reflection", "Mac DeMarco"],
      ["Show Me How", "Men I Trust"],
      ["Numb", "Men I Trust"],
      ["The Less I Know The Better", "Tame Impala"],
      ["Eventually", "Tame Impala"],
    ],
    extraArtists: ["Tame Impala", "Men I Trust", "Mac DeMarco", "Khruangbin", "Crumb", "Parcels", "Toro y Moi"],
    extraWords: ["Haze", "Loom", "Prism", "Tape", "Meadow", "Echo", "Sway", "Amber", "Fuzz", "Tide"],
  },
  {
    cx: 0.08,
    cy: 0.74,
    radius: 0.17,
    count: 14,
    tint: "#8b5cf6", // soft violet outlier island
    coreTracks: [
      ["Nude", "Radiohead"],
      ["Weird Fishes", "Radiohead"],
      ["Teardrop", "Massive Attack"],
      ["Glory Box", "Portishead"],
      ["All I Need", "Radiohead"],
    ],
    extraArtists: ["Radiohead", "Portishead", "Massive Attack", "Thom Yorke", "James Blake"],
    extraWords: ["Fog", "Nocturne", "Bell", "Rain", "Trench", "Faint"],
  },
];

// Bridge / transition tracks sitting naturally in the open space between spheres
const BRIDGE_SEEDS: Array<[string, string, number, number, number]> = [
  ["Breathe Deeper", "Tame Impala", 0.38, -0.28, 4],
  ["Chanel", "Frank Ocean", -0.44, 0.24, 2],
  ["Wait", "M83", -0.46, 0.62, 0],
  ["Delilah (pull me out of this)", "Fred again..", -0.48, -0.34, 3],
  ["Lover Is a Day", "Cuco", 0.42, 0.24, 1],
  ["Pyramids", "Frank Ocean", -0.42, 0.12, 2],
  ["On Melancholy Hill", "Gorillaz", 0.44, -0.14, 4],
  ["Intro", "The xx", 0.36, 0.64, 1],
  ["Everything In Its Right Place", "Radiohead", -0.34, 0.66, 5],
  ["Kids", "MGMT", -0.52, 0.02, 0],
  ["Redbone (Live)", "Childish Gambino", 0.24, -0.44, 2],
  ["Rumble", "Skrillex & Fred again..", -0.56, -0.46, 3],
  ["Show Me How (Garage)", "Men I Trust", 0.56, -0.26, 4],
  ["Motion Picture Soundtrack", "Radiohead", 0.34, 0.72, 5],
  ["Daydreaming", "Radiohead", 0.42, 0.46, 1],
  ["Instant Crush", "Daft Punk", -0.54, 0.34, 0],
  ["New Person, Same Old Mistakes", "Tame Impala", 0.32, -0.22, 4],
  ["Feel It All Around", "Washed Out", 0.52, 0.08, 1],
];

function rand(seed: number): number {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453123;
  return x - Math.floor(x);
}

// Box-Muller approximate Gaussian in [-1, 1] for realistic dense-core / soft-edge clusters
function gauss(seed: number): number {
  const u1 = Math.max(0.0001, rand(seed));
  const u2 = rand(seed + 19.37);
  return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2) * 0.42;
}

export function buildMockGalaxy(): GalaxyPayload {
  const tracks: TrackNode[] = [];
  const spheres: VibeSphere[] = [];

  CLUSTER_SEEDS.forEach((seed, sIdx) => {
    const sphereTracks: Array<{ id: string; title: string; artist: string }> = [];

    for (let tIdx = 0; tIdx < seed.count; tIdx++) {
      const id = `mock_${sIdx}_${tIdx}`;
      let title: string;
      let artist: string;
      if (tIdx < seed.coreTracks.length) {
        [title, artist] = seed.coreTracks[tIdx];
      } else {
        const w1 = seed.extraWords[tIdx % seed.extraWords.length];
        const w2 = seed.extraWords[(tIdx * 3 + 2) % seed.extraWords.length];
        title = w1 === w2 ? `${w1} II` : `${w1} ${w2}`;
        artist = seed.extraArtists[tIdx % seed.extraArtists.length];
      }

      // Realistic Gaussian-ish scatter with slight elliptical organic tilt per cluster
      const gx = gauss(sIdx * 1000 + tIdx * 17 + 1);
      const gy = gauss(sIdx * 1000 + tIdx * 23 + 7);
      const rMag = Math.hypot(gx, gy);
      const clampedScale = rMag > 0.94 ? 0.94 / rMag : 1;

      const x = seed.cx + gx * clampedScale * seed.radius;
      const y = seed.cy + gy * clampedScale * seed.radius;

      tracks.push({ id, title, artist, x, y, sphere_id: sIdx });
      sphereTracks.push({ id, title, artist });
    }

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

  // Add realistic bridge tracks between clusters
  BRIDGE_SEEDS.forEach(([title, artist, x, y, sphereId], bIdx) => {
    tracks.push({
      id: `bridge_${bIdx}`,
      title,
      artist,
      x,
      y,
      sphere_id: sphereId,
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
      const cosine = Math.max(0.15, Math.min(0.98, 1 - dist * 0.62));
      const ytRank = Math.max(0.25, 0.94 - (idx % 9) * 0.07);
      const novelty = 0.30 + rand(idx * 13 + Math.round(target.x * 100)) * 0.62;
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
    { x: -0.92, y: 0.52 },
    { x: -0.48, y: 0.24 },
    { x: -0.06, y: -0.06 },
    { x: 0.42, y: -0.28 },
    { x: 0.86, y: -0.52 },
  ];
  return { raw, waypoints: resamplePolyline(raw, steps) };
}

export function buildInitialMockState(galaxy: GalaxyPayload): AtlasState {
  const { raw, waypoints } = buildDemoFlightPath(6);
  const magnet = { x: -0.50, y: 0.24 };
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
      x: -0.88,
      y: 0.55,
      ts: Date.now() - 45_000,
    },
    {
      id: "ev_2",
      track_id: "mock_2_0",
      title: "Nights",
      artist: "Frank Ocean",
      reward: 1.0,
      kind: "full",
      x: -0.04,
      y: -0.04,
      ts: Date.now() - 190_000,
    },
    {
      id: "ev_3",
      track_id: "mock_3_1",
      title: "Genesis",
      artist: "Justice",
      reward: -1.0,
      kind: "skip_ick",
      x: -0.82,
      y: -0.60,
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
    rocchio_pull_2d: { x: -0.78, y: 0.44 },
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
      `[PLAYGROUND] Loaded ${galaxy.tracks.length} tracks across ${galaxy.spheres.length} vibe territories.`,
      "[LEASH] Active 6-step trajectory across bridge tracks.",
      "[PHONE] Detected +2.5 Like on Midnight City.",
    ],
  };
}
