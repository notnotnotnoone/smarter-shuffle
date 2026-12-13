import { mulberry32 } from "./rng";
import type { EngineConfigSummary, GalaxyPayload, GalaxySystem, GalaxyTrack } from "../types/galaxy";

/** Planets past this many per system render as an asteroid belt (spec §3). */
export const PLANET_LIMIT = 40;

interface ClusterSeed {
  center: [number, number, number];
  count: number;
  core: Array<[string, string]>;
  artists: string[];
  words: string[];
}

// Uneven, hand-tuned clusters. The first core track of each cluster becomes its star.
const CLUSTERS: ClusterSeed[] = [
  {
    center: [-14, 3, -4],
    count: 52,
    core: [
      ["Midnight City", "M83"], ["Nightcall", "Kavinsky"], ["Resonance", "HOME"], ["Sunset", "The Midnight"],
      ["A Real Hero", "College"], ["Tech Noir", "GUNSHIP"], ["Veridis Quo", "Daft Punk"],
      ["🌙 Moonlight Drive (Night Mix)", "FM-84"],
    ],
    artists: ["Timecop1983", "FM-84", "Chromatics", "Kavinsky", "Com Truise", "Daft Punk", "M83"],
    words: ["Neon", "Drive", "VHS", "Horizon", "Pulse", "Afterglow", "Chrome", "Static", "Mirage", "Velvet"],
  },
  {
    center: [12, 5, -8],
    count: 34,
    core: [
      ["Holocene", "Bon Iver"], ["Motion Sickness", "Phoebe Bridgers"], ["Space Song", "Beach House"],
      ["Myth", "Beach House"], ["Apocalypse", "Cigarettes After Sex"], ["Cherry Wine", "Hozier"],
    ],
    artists: ["Bon Iver", "Phoebe Bridgers", "Beach House", "Sufjan Stevens", "Fleet Foxes", "Big Thief"],
    words: ["Cedar", "Winter", "Porch", "Glass", "Hollow", "Paper", "Creek", "Moth", "Linen", "Drift"],
  },
  {
    center: [0, -1, 6],
    count: 58,
    core: [
      ["Nights", "Frank Ocean"], ["Redbone", "Childish Gambino"], ["Pink + White", "Frank Ocean"],
      ["EARFQUAKE", "Tyler, The Creator"], ["Them Changes", "Thundercat"], ["Get You", "Daniel Caesar"],
      ["Untitled 07 (Levitate) — Extended Interlude Version From The Deluxe Edition", "Kendrick Lamar"],
    ],
    artists: ["Frank Ocean", "Tyler, The Creator", "Steve Lacy", "SZA", "Kali Uchis", "Blood Orange", "Solange"],
    words: ["Velour", "Peach", "Sunday", "Solstice", "Golden", "Subway", "Breeze", "Satin", "Dusk", "Bloom"],
  },
  {
    center: [-11, -7, 10],
    count: 24,
    core: [
      ["Archangel", "Burial"], ["Windowlicker", "Aphex Twin"], ["Genesis", "Justice"], ["Glue", "Bicep"],
      ["Apricots", "Bicep"], ["Xtal", "Aphex Twin"],
    ],
    artists: ["Aphex Twin", "Bicep", "Four Tet", "Fred again..", "Overmono", "Floating Points", "Burial"],
    words: ["Sub", "Break", "Klang", "Loop", "Acid", "Circuit", "Wire", "Ghost", "Valve", "Phase"],
  },
  {
    center: [15, -6, 7],
    count: 41,
    core: [
      ["Let It Happen", "Tame Impala"], ["Borderline", "Tame Impala"], ["Show Me How", "Men I Trust"],
      ["Chamber of Reflection", "Mac DeMarco"], ["Numb", "Men I Trust"], ["Eventually", "Tame Impala"],
    ],
    artists: ["Tame Impala", "Men I Trust", "Mac DeMarco", "Khruangbin", "Crumb", "Parcels", "Toro y Moi"],
    words: ["Haze", "Loom", "Prism", "Tape", "Meadow", "Echo", "Sway", "Amber", "Fuzz", "Tide"],
  },
  {
    center: [2, 9, -15],
    count: 18,
    core: [
      ["夜に駆ける", "YOASOBI"], ["Plastic Love", "Mariya Takeuchi"], ["Stay With Me", "Miki Matsubara"],
      ["Mayonaka no Door", "Miki Matsubara"], ["アイドル", "YOASOBI"],
    ],
    artists: ["Mariya Takeuchi", "Tatsuro Yamashita", "YOASOBI", "Anri", "Taeko Ohnuki"],
    words: ["Neon", "Tokyo", "Coast", "Summer", "Rain", "Window", "Drive", "Night", "Glow", "Ride"],
  },
  // A system that holds only its star (degenerate case, spec Review Focus 2).
  { center: [-3, 12, 14], count: 1, core: [["Clair de Lune", "Claude Debussy"]], artists: [], words: [] },
];

const COMET_COUNT = 18;
const HUES = 6;

const DEFAULT_CONFIG: EngineConfigSummary = {
  seed_playlist: "Night Drive Seeds",
  disliked_playlist: "Disliked songs",
  client_id: "",
  has_client_secret: false,
  redirect_uri: "http://127.0.0.1:8888/callback",
};

export function generateMockGalaxy(opts: { seed: number; size: "normal" | "large" | "empty" }): GalaxyPayload {
  const rand = mulberry32(opts.seed);
  const pick = <T,>(xs: T[]) => xs[Math.floor(rand() * xs.length)];

  if (opts.size === "empty") {
    return {
      systems: [],
      config: DEFAULT_CONFIG,
      tracks: CLUSTERS[0].core.slice(0, 3).map(([title, artist], i) => ({
        id: `trk-empty-${i}`, title, artist, x: 0, y: 0, z: 0, system_id: -1, orbit_r: 0, role: "planet" as const,
      })),
    };
  }

  const scale = opts.size === "large" ? 9 : 1;
  const systems: GalaxySystem[] = [];
  const tracks: GalaxyTrack[] = [];

  CLUSTERS.forEach((c, sysId) => {
    const count = c.count === 1 ? 1 : c.count * scale;
    const size = 1.2 + 0.32 * Math.sqrt(count);
    const members: Array<{ title: string; artist: string; dist: number }> = [];
    for (let i = 0; i < count; i++) {
      const [title, artist] =
        i < c.core.length ? c.core[i] : [`${pick(c.words)} ${pick(c.words)}`, pick(c.artists)];
      // star at 0; others skewed so most sit mid-orbit and a few far out
      const dist = i === 0 ? 0 : Math.pow(rand(), 0.75) * (0.6 + rand() * 0.4);
      members.push({ title, artist, dist });
    }
    const maxDist = Math.max(...members.map((m) => m.dist), 1e-9);
    const ranked = members
      .map((m, i) => ({ ...m, i, orbit_r: m.dist / maxDist }))
      .sort((a, b) => a.orbit_r - b.orbit_r);
    ranked.forEach((m, rank) => {
      const id = `trk-${sysId}-${m.i}`;
      const role = rank === 0 ? "star" : rank <= PLANET_LIMIT ? "planet" : "belt";
      const j = () => (rand() * 2 - 1) * size;
      tracks.push({
        id, title: m.title, artist: m.artist,
        x: c.center[0] + (rank === 0 ? 0 : j()), y: c.center[1] + (rank === 0 ? 0 : j()), z: c.center[2] + (rank === 0 ? 0 : j()),
        system_id: sysId, orbit_r: rank === 0 ? 0 : m.orbit_r, role,
      });
    });
    const star = ranked[0];
    systems.push({
      id: sysId, star_track_id: `trk-${sysId}-${star.i}`, label: `${star.title} — ${star.artist}`,
      hue_index: sysId % HUES, x: c.center[0], y: c.center[1], z: c.center[2], size,
    });
  });

  // Comets: bridge songs between two of the populated systems.
  const populated = systems.filter((s) => CLUSTERS[s.id].count > 1);
  for (let i = 0; i < COMET_COUNT * (opts.size === "large" ? 3 : 1); i++) {
    const a = pick(populated);
    let b = pick(populated);
    while (b.id === a.id) b = pick(populated);
    const ca = CLUSTERS[a.id];
    const cb = CLUSTERS[b.id];
    tracks.push({
      id: `comet-${i}`,
      title: `${pick(ca.words)} ${pick(cb.words)}`,
      artist: rand() < 0.5 ? pick(ca.artists) : pick(cb.artists),
      x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, z: (a.z + b.z) / 2,
      system_id: a.id, orbit_r: 0.5 + rand() * 0.5, role: "comet", comet_systems: [a.id, b.id],
    });
  }

  return { tracks, systems, config: DEFAULT_CONFIG };
}
