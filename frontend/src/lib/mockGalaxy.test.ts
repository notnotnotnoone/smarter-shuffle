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
});
