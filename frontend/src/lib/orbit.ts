import { hashUnit } from "./hash";
import type { GalaxySystem, GalaxyTrack } from "../types/galaxy";

const clamp01 = (v: number) => (Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 0);

/** Orbit radius in world units: closest songs at 25% of the system size, farthest at 100%. */
export function orbitRadius(orbit_r: number, systemSize: number): number {
  return systemSize * (0.25 + 0.75 * clamp01(orbit_r));
}

export interface OrbitPose {
  phase: number;
  tiltX: number;
  tiltZ: number;
  /** Angular speed in rad/s at unit radius; scaled by 1/sqrt(radius) in planetPosition. */
  speed: number;
}

const MAX_TILT = 0.35;

export function orbitPose(trackId: string): OrbitPose {
  return {
    phase: hashUnit(trackId, 1) * Math.PI * 2,
    tiltX: (hashUnit(trackId, 2) * 2 - 1) * MAX_TILT,
    tiltZ: (hashUnit(trackId, 3) * 2 - 1) * MAX_TILT,
    speed: 0.18 + hashUnit(trackId, 4) * 0.08,
  };
}

/** World position of any track: stars at their system center, comets drifting between two systems,
 *  planets and belt on orbits; tracks without a known system keep their raw projection. */
export function trackPosition(
  track: GalaxyTrack,
  systems: Map<number, GalaxySystem>,
  tSec: number,
): [number, number, number] {
  if (track.role === "comet" && track.comet_systems) {
    const a = systems.get(track.comet_systems[0]);
    const b = systems.get(track.comet_systems[1]);
    if (a && b) {
      const pose = orbitPose(track.id);
      const k = (Math.sin(pose.phase + tSec * pose.speed * 0.35) + 1) / 2;
      const w = Math.sin(pose.phase * 3 + tSec * 0.5); // small wobble, at most 1 unit
      return [a.x + (b.x - a.x) * k + w * pose.tiltX * 2, a.y + (b.y - a.y) * k + w * 0.5, a.z + (b.z - a.z) * k + w * pose.tiltZ * 2];
    }
  }
  const sys = systems.get(track.system_id);
  if (!sys) return [track.x, track.y, track.z];
  if (track.role === "star") return [sys.x, sys.y, sys.z];
  return planetPosition(track, sys, tSec);
}

/** World position of a planet at time tSec: a circle of orbitRadius in a tilted plane around the system center. */
export function planetPosition(
  track: GalaxyTrack,
  system: GalaxySystem,
  tSec: number,
): [number, number, number] {
  const r = orbitRadius(track.orbit_r, system.size);
  const pose = orbitPose(track.id);
  const a = pose.phase + (pose.speed / Math.sqrt(Math.max(r, 0.1))) * tSec;
  // point on the XZ circle
  let x = Math.cos(a) * r;
  let y = 0;
  let z = Math.sin(a) * r;
  // tilt around X
  const cx = Math.cos(pose.tiltX);
  const sx = Math.sin(pose.tiltX);
  [y, z] = [y * cx - z * sx, y * sx + z * cx];
  // tilt around Z
  const cz = Math.cos(pose.tiltZ);
  const sz = Math.sin(pose.tiltZ);
  [x, y] = [x * cz - y * sz, x * sz + y * cz];
  return [system.x + x, system.y + y, system.z + z];
}
