import { describe, expect, it } from "vitest";
import { generateMockGalaxy } from "./mockGalaxy";

const normal = generateMockGalaxy({ seed: 7, size: "normal" });

describe("generateMockGalaxy", () => {
  it("is deterministic for a seed", () => {
    expect(generateMockGalaxy({ seed: 7, size: "normal" })).toEqual(normal);
  });

  it("each system has exactly one star matching star_track_id", () => {
    for (const sys of normal.systems) {
      const stars = normal.tracks.filter((t) => t.system_id === sys.id && t.role === "star");
      expect(stars).toHaveLength(1);
      expect(stars[0].id).toBe(sys.star_track_id);
      expect(sys.label).toBe(`${stars[0].title} — ${stars[0].artist}`);
    }
  });

  it("orbit_r is within [0,1] and planets per system <= 40", () => {
    for (const t of normal.tracks) {
      expect(t.orbit_r).toBeGreaterThanOrEqual(0);
      expect(t.orbit_r).toBeLessThanOrEqual(1);
    }
    for (const sys of normal.systems) {
      const planets = normal.tracks.filter((t) => t.system_id === sys.id && t.role === "planet");
      expect(planets.length).toBeLessThanOrEqual(40);
    }
  });

  it("systems are uneven", () => {
    const counts = new Set(
      normal.systems.map((s) => normal.tracks.filter((t) => t.system_id === s.id).length),
    );
    expect(counts.size).toBeGreaterThan(3);
  });

  it("comets reference two different systems", () => {
    const comets = normal.tracks.filter((t) => t.role === "comet");
    expect(comets.length).toBeGreaterThan(0);
    for (const c of comets) {
      expect(c.comet_systems).toBeDefined();
      expect(c.comet_systems![0]).not.toBe(c.comet_systems![1]);
      expect(c.system_id).toBe(c.comet_systems![0]);
    }
  });

  it("large has >= 2000 tracks and uses belt", () => {
    const large = generateMockGalaxy({ seed: 1, size: "large" });
    expect(large.tracks.length).toBeGreaterThanOrEqual(2000);
    expect(large.tracks.some((t) => t.role === "belt")).toBe(true);
  });

  it("empty has < 5 tracks and no systems", () => {
    const empty = generateMockGalaxy({ seed: 1, size: "empty" });
    expect(empty.tracks.length).toBeLessThan(5);
    expect(empty.systems).toHaveLength(0);
  });

  it("single-track system has only a star", () => {
    const lone = normal.systems.filter(
      (s) => normal.tracks.filter((t) => t.system_id === s.id && t.role !== "comet").length === 1,
    );
    expect(lone.length).toBeGreaterThanOrEqual(1);
  });

  it("includes long, non-Latin and emoji titles", () => {
    const titles = normal.tracks.map((t) => t.title);
    expect(titles.some((t) => t.length >= 60)).toBe(true);
    expect(titles.some((t) => /[぀-ヿ一-鿿]/.test(t))).toBe(true);
    expect(titles.some((t) => /\p{Extended_Pictographic}/u.test(t))).toBe(true);
  });

  describe("looks like real embeddings", () => {
    const big = normal.systems.filter((sys) => normal.tracks.filter((t) => t.system_id === sys.id && t.role !== "comet").length >= 20);
    const offsets = (sysId: number) => {
      const sys = normal.systems.find((s) => s.id === sysId)!;
      return normal.tracks
        .filter((t) => t.system_id === sysId && (t.role === "planet" || t.role === "belt"))
        .map((t) => ({ t, v: [t.x - sys.x, t.y - sys.y, t.z - sys.z] as const }));
    };

    it("orbit_r is the song's raw distance from the star, normalized", () => {
      for (const sys of big) {
        const o = offsets(sys.id);
        const max = Math.max(...o.map(({ v }) => Math.hypot(...v)));
        for (const { t, v } of o) expect(t.orbit_r).toBeCloseTo(Math.hypot(...v) / max, 6);
      }
    });

    it("clusters are lopsided, not even shells around the star", () => {
      const lopsided = big.filter((sys) => {
        const o = offsets(sys.id);
        const sum = [0, 0, 0];
        for (const { v } of o) {
          const len = Math.hypot(...v);
          for (let k = 0; k < 3; k++) sum[k] += v[k] / len;
        }
        return Math.hypot(...sum) / o.length > 0.15; // mean direction clearly non-zero
      });
      expect(lopsided.length).toBeGreaterThanOrEqual(Math.ceil(big.length / 2));
    });

    it("most songs sit well inside, with a few far outliers", () => {
      for (const sys of big) {
        const rs = offsets(sys.id).map(({ t }) => t.orbit_r).sort((a, b) => a - b);
        expect(rs[Math.floor(rs.length / 2)]).toBeLessThan(0.6);
        expect(rs[rs.length - 1]).toBe(1);
      }
    });

    it("titles are real-looking, not generated word pairs", () => {
      const planets = normal.tracks.filter((t) => t.role === "planet");
      const unique = new Set(planets.map((t) => `${t.title}|${t.artist}`));
      expect(unique.size).toBe(planets.length);
    });
  });
});
