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
