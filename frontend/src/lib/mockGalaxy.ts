import { mulberry32 } from "./rng";
import type { EngineConfigSummary, GalaxyPayload, GalaxySystem, GalaxyTrack } from "../types/galaxy";

/** Planets past this many per system render as an asteroid belt (spec §3). */
export const PLANET_LIMIT = 40;

interface ClusterSeed {
  center: [number, number, number];
  count: number;
  /** Real songs; the first is the star (medoid). Extra members are versions of these (live, remix, demo…). */
  songs: Array<[string, string]>;
}

// Uneven clusters, like a real library: one big home genre, a long tail, a lone outlier.
const CLUSTERS: ClusterSeed[] = [
  {
    center: [-14, 3, -4],
    count: 52,
    songs: [
      ["Midnight City", "M83"], ["Nightcall", "Kavinsky"], ["Resonance", "HOME"], ["Sunset", "The Midnight"],
      ["A Real Hero", "College"], ["Tech Noir", "GUNSHIP"], ["Veridis Quo", "Daft Punk"], ["Wait", "M83"],
      ["Outrun", "Kavinsky"], ["Days of Thunder", "The Midnight"], ["Running in the Night", "FM-84"],
      ["🌙 Moonlight Drive (Night Mix)", "FM-84"], ["Tadow", "Masego"], ["Kids", "Current Joys"],
      ["Back in Time", "Timecop1983"], ["Cycle", "Com Truise"], ["Kill for Love", "Chromatics"],
      ["Digital Love", "Daft Punk"], ["Turbo Killer", "Carpenter Brut"], ["Shadows", "The Midnight"],
      ["Lost Boy", "The Midnight"], ["Turbulence", "Kavinsky"], ["Something About Us", "Daft Punk"],
      ["Outside", "Timecop1983"], ["Tear Drop", "Kavinsky"], ["We Own the Sky", "M83"],
    ],
  },
  {
    center: [12, 5, -8],
    count: 34,
    songs: [
      ["Holocene", "Bon Iver"], ["Motion Sickness", "Phoebe Bridgers"], ["Space Song", "Beach House"],
      ["Myth", "Beach House"], ["Apocalypse", "Cigarettes After Sex"], ["Cherry Wine", "Hozier"],
      ["Skinny Love", "Bon Iver"], ["Kyoto", "Phoebe Bridgers"], ["Mystery of Love", "Sufjan Stevens"],
      ["White Winter Hymnal", "Fleet Foxes"], ["Not", "Big Thief"], ["Re: Stacks", "Bon Iver"],
      ["Chicago", "Sufjan Stevens"], ["Garden Song", "Phoebe Bridgers"], ["Mykonos", "Fleet Foxes"],
      ["Masterpiece", "Big Thief"], ["Lazuli", "Beach House"], ["Fourth of July", "Sufjan Stevens"],
    ],
  },
  {
    center: [0, -1, 6],
    count: 58,
    songs: [
      ["Nights", "Frank Ocean"], ["Redbone", "Childish Gambino"], ["Pink + White", "Frank Ocean"],
      ["EARFQUAKE", "Tyler, The Creator"], ["Them Changes", "Thundercat"], ["Get You", "Daniel Caesar"],
      ["Untitled 07 (Levitate) — Extended Interlude Version From The Deluxe Edition", "Kendrick Lamar"],
      ["Ivy", "Frank Ocean"], ["Self Control", "Frank Ocean"], ["See You Again", "Tyler, The Creator"],
      ["Dark Red", "Steve Lacy"], ["Good Days", "SZA"], ["Telepatía", "Kali Uchis"], ["Champagne Coast", "Blood Orange"],
      ["Cranes in the Sky", "Solange"], ["Thinkin Bout You", "Frank Ocean"], ["Bad Habit", "Steve Lacy"],
      ["Snooze", "SZA"], ["After the Storm", "Kali Uchis"], ["Best Part", "Daniel Caesar"],
      ["Japanese Denim", "Daniel Caesar"], ["Boredom", "Tyler, The Creator"], ["Solo", "Frank Ocean"],
      ["Location", "Khalid"], ["Pyramids", "Frank Ocean"], ["Garden (Say It Like Dat)", "SZA"],
    ],
  },
  {
    center: [-11, -7, 10],
    count: 24,
    songs: [
      ["Archangel", "Burial"], ["Windowlicker", "Aphex Twin"], ["Genesis", "Justice"], ["Glue", "Bicep"],
      ["Apricots", "Bicep"], ["Xtal", "Aphex Twin"], ["Baby", "Four Tet"], ["Marea (we've lost dancing)", "Fred again.."],
      ["So U Kno", "Overmono"], ["LesAlpx", "Floating Points"], ["Near Dark", "Burial"], ["Avril 14th", "Aphex Twin"],
      ["Opal", "Four Tet"], ["Delilah (pull me out of this)", "Fred again.."],
    ],
  },
  {
    center: [15, -6, 7],
    count: 41,
    songs: [
      ["Let It Happen", "Tame Impala"], ["Borderline", "Tame Impala"], ["Show Me How", "Men I Trust"],
      ["Chamber of Reflection", "Mac DeMarco"], ["Numb", "Men I Trust"], ["Eventually", "Tame Impala"],
      ["Maria También", "Khruangbin"], ["Locket", "Crumb"], ["Tieduprightnow", "Parcels"], ["Ocean", "Toro y Moi"],
      ["The Less I Know the Better", "Tame Impala"], ["My Kind of Woman", "Mac DeMarco"], ["Tailwhip", "Men I Trust"],
      ["Time (You and I)", "Khruangbin"], ["Bones", "Crumb"], ["Freaks", "Surf Curse"], ["Feels Like We Only Go Backwards", "Tame Impala"],
      ["Salad Days", "Mac DeMarco"], ["Overcome", "Parcels"], ["Cola", "Toro y Moi"],
    ],
  },
  {
    center: [2, 9, -15],
    count: 18,
    songs: [
      ["夜に駆ける", "YOASOBI"], ["Plastic Love", "Mariya Takeuchi"], ["真夜中のドア〜Stay With Me", "Miki Matsubara"],
      ["アイドル", "YOASOBI"], ["Ride on Time", "Tatsuro Yamashita"], ["Last Summer Whisper", "Anri"],
      ["4:00 A.M.", "Taeko Ohnuki"], ["Sparkle", "Tatsuro Yamashita"], ["Remember Summer Days", "Anri"],
      ["Telephone Number", "Junko Ohashi"], ["群青", "YOASOBI"], ["September", "Mariya Takeuchi"],
    ],
  },
  // A system that holds only its star (degenerate case, spec Review Focus 2).
  { center: [-3, 12, 14], count: 1, songs: [["Clair de Lune", "Claude Debussy"]] },
];

/** Versions a real library collects of the same song. */
const VERSIONS = [
  " (Live)", " - Remastered", " (Demo)", " (Acoustic)", " - Radio Edit", " (Extended Mix)", " (Slowed)",
  " - Live at KEXP", " (Remix)", " - Instrumental", " (Sped Up)", " - 2011 Version", " (Night Version)",
];

const gauss = (rand: () => number) => {
  const u = Math.max(rand(), 1e-9);
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rand());
};
const unitVec = (rand: () => number): [number, number, number] => {
  const u = rand() * 2 - 1;
  const phi = rand() * Math.PI * 2;
  const s = Math.sqrt(1 - u * u);
  return [s * Math.cos(phi), u, s * Math.sin(phi)];
};

const COMET_COUNT = 18;
/** Songs that sit between scenes (bridges). */
const BRIDGES: Array<[string, string]> = [
  ["Breathe Deeper", "Tame Impala"], ["Pink Matter", "Frank Ocean"], ["Kiara", "Bonobo"], ["Two Weeks", "FKA twigs"],
  ["Retrograde", "James Blake"], ["Instant Crush", "Daft Punk"], ["Self Care", "Mac Miller"], ["Sunflower", "Rex Orange County"],
  ["Ribs", "Lorde"], ["Ultralight Beam", "Kanye West"], ["Nikes", "Frank Ocean"], ["Electric Feel", "MGMT"],
  ["Djinn", "Flying Lotus"], ["Kerala", "Bonobo"], ["Gooey", "Glass Animals"], ["Weird Fishes", "Radiohead"],
  ["Teardrop", "Massive Attack"], ["Smile", "Wolf Alice"],
];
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
      tracks: CLUSTERS[0].songs.slice(0, 3).map(([title, artist], i) => ({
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

    // Unique titles: the real songs first, then versions of them.
    const names: Array<[string, string]> = [];
    const seen = new Set<string>();
    for (let i = 0; names.length < count; i++) {
      const [title, artist] = c.songs[i % c.songs.length];
      const round = Math.floor(i / c.songs.length);
      const t = round === 0 ? title : `${title}${VERSIONS[(round - 1 + i) % VERSIONS.length]}${round > VERSIONS.length ? ` ${round}` : ""}`;
      if (!seen.has(`${t}|${artist}`)) {
        seen.add(`${t}|${artist}`);
        names.push([t, artist]);
      }
    }

    // Embedding-like shape: 1–3 uneven sub-genre lobes off to one side of the star,
    // stretched along their own axes, plus far outliers and songs drifting toward other clusters.
    const lobes = Array.from({ length: 1 + Math.floor(rand() * 3) }, () => ({
      dir: unitVec(rand),
      dist: size * (0.2 + rand() * 0.45),
      sigma: [size * (0.15 + rand() * 0.35), size * (0.1 + rand() * 0.25), size * (0.15 + rand() * 0.35)],
      weight: 0.3 + rand(),
    }));
    const totalW = lobes.reduce((w, l) => w + l.weight, 0);
    const others = CLUSTERS.filter((o, j) => j !== sysId && o.count > 1);

    const offsets: Array<[number, number, number]> = names.map((_, i) => {
      if (i === 0) return [0, 0, 0]; // the star: the medoid
      const roll = rand();
      if (roll < 0.05) {
        const d = unitVec(rand);
        const k = size * (1.1 + rand() * 0.6);
        return [d[0] * k, d[1] * k, d[2] * k];
      }
      if (roll < 0.13 && others.length) {
        const o = others[Math.floor(rand() * others.length)].center;
        const v = [o[0] - c.center[0], o[1] - c.center[1], o[2] - c.center[2]];
        const len = Math.hypot(...v);
        const k = size * (0.7 + rand() * 0.6);
        return [(v[0] / len) * k + gauss(rand) * 0.3, (v[1] / len) * k + gauss(rand) * 0.3, (v[2] / len) * k + gauss(rand) * 0.3];
      }
      let pickW = rand() * totalW;
      const lobe = lobes.find((l) => (pickW -= l.weight) <= 0) ?? lobes[0];
      return [
        lobe.dir[0] * lobe.dist + gauss(rand) * lobe.sigma[0],
        lobe.dir[1] * lobe.dist + gauss(rand) * lobe.sigma[1],
        lobe.dir[2] * lobe.dist + gauss(rand) * lobe.sigma[2],
      ];
    });

    const maxDist = Math.max(...offsets.map((v) => Math.hypot(...v)), 1e-9);
    const ranked = names
      .map(([title, artist], i) => ({ title, artist, i, off: offsets[i], orbit_r: i === 0 ? 0 : Math.hypot(...offsets[i]) / maxDist }))
      .sort((a, b) => (a.i === 0 ? -1 : b.i === 0 ? 1 : a.orbit_r - b.orbit_r));
    ranked.forEach((m, rank) => {
      tracks.push({
        id: `trk-${sysId}-${m.i}`, title: m.title, artist: m.artist,
        x: c.center[0] + m.off[0], y: c.center[1] + m.off[1], z: c.center[2] + m.off[2],
        system_id: sysId, orbit_r: m.orbit_r,
        role: rank === 0 ? "star" : rank <= PLANET_LIMIT ? "planet" : "belt",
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
    const [title, artist] = pick(BRIDGES);
    tracks.push({
      id: `comet-${i}`,
      title: i < BRIDGES.length ? title : `${title}${pick(VERSIONS)}`,
      artist,
      x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, z: (a.z + b.z) / 2,
      system_id: a.id, orbit_r: 0.5 + rand() * 0.5, role: "comet", comet_systems: [a.id, b.id],
    });
  }

  return { tracks, systems, config: DEFAULT_CONFIG };
}
