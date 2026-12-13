import { describe, expect, it } from "vitest";
import { hashUnit } from "./hash";
import { orbitPose, orbitRadius, planetPosition, trackPosition } from "./orbit";
import type { GalaxySystem, GalaxyTrack } from "../types/galaxy";

const system: GalaxySystem = {
  id: 0, star_track_id: "s", label: "Star — A", hue_index: 0, x: 3, y: -2, z: 5, size: 4,
};
const track = (id: string, orbit_r: number): GalaxyTrack => ({
  id, title: id, artist: "a", x: 0, y: 0, z: 0, system_id: 0, orbit_r, role: "planet",
});
const dist = (p: [number, number, number]) =>
  Math.hypot(p[0] - system.x, p[1] - system.y, p[2] - system.z);

describe("orbit", () => {
  it("distance to system center equals orbitRadius at any time", () => {
    const t = track("planet-1", 0.6);
    for (const time of [0, 7.3, 1000]) {
      expect(dist(planetPosition(t, system, time))).toBeCloseTo(orbitRadius(0.6, system.size), 6);
    }
  });

  it("orbit_r 0 sits at minimum radius", () => {
    expect(orbitRadius(0, 4)).toBeCloseTo(1, 9);
    const p = planetPosition(track("x", Number.NaN), system, 3);
    expect(p.every((v) => Number.isFinite(v))).toBe(true);
    expect(dist(p)).toBeCloseTo(1, 6);
  });

  it("pose is stable per id and differs across ids", () => {
    expect(orbitPose("a")).toEqual(orbitPose("a"));
    expect(orbitPose("a").phase).not.toBe(orbitPose("b").phase);
  });

  it("trackPosition puts stars at the center and comets between their systems", () => {
    const other: GalaxySystem = { ...system, id: 1, x: -7, y: 4, z: 1 };
    const systems = new Map([[0, system], [1, other]]);
    const star = { ...track("s", 0), role: "star" as const };
    expect(trackPosition(star, systems, 12)).toEqual([3, -2, 5]);
    const comet = { ...track("c", 0.5), role: "comet" as const, comet_systems: [0, 1] as [number, number] };
    for (const time of [0, 4, 40]) {
      const p = trackPosition(comet, systems, time);
      // within the bounding box of the two centers (plus a small wobble)
      expect(p[0]).toBeGreaterThanOrEqual(-7 - 1.01);
      expect(p[0]).toBeLessThanOrEqual(3 + 1.01);
    }
    const orphan = { ...track("o", 0.5), system_id: 99, x: 1, y: 2, z: 3 };
    expect(trackPosition(orphan, systems, 5)).toEqual([1, 2, 3]);
  });

  it("hashUnit stays in [0,1)", () => {
    for (let i = 0; i < 1000; i++) {
      const v = hashUnit(`id-${i}`, i % 4);
      expect(v).toBeGreaterThanOrEqual(0);
      expect(v).toBeLessThan(1);
    }
  });
});
