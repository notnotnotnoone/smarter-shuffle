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

/** Spin axis of a system's cloud: mostly upright, tilted per system so systems don't all turn alike. */
export function systemAxis(sys: GalaxySystem): [number, number, number] {
  const tilt = hashUnit(`sys-${sys.id}`, 1) * 0.6;
  const yaw = hashUnit(`sys-${sys.id}`, 2) * Math.PI * 2;
  return [Math.sin(tilt) * Math.cos(yaw), Math.cos(tilt), Math.sin(tilt) * Math.sin(yaw)];
}

/** Angular speed (rad/s) of a song around its star: inner songs turn a little faster (gentle shear). */
export function spinSpeed(orbit_r: number): number {
  return 0.04 + 0.05 * (1 - clamp01(orbit_r));
}

/** Unit direction from the star to the song in the raw embedding projection (hash fallback if they coincide). */
function offsetDir(track: GalaxyTrack, system: GalaxySystem): [number, number, number] {
  let dx = track.x - system.x;
  let dy = track.y - system.y;
  let dz = track.z - system.z;
  let len = Math.hypot(dx, dy, dz);
  if (!(len > 1e-9)) {
    const u = hashUnit(track.id, 5) * 2 - 1;
    const phi = hashUnit(track.id, 6) * Math.PI * 2;
    const s = Math.sqrt(1 - u * u);
    [dx, dy, dz, len] = [s * Math.cos(phi), u, s * Math.sin(phi), 1];
  }
  return [dx / len, dy / len, dz / len];
}

/** World position of a planet at time tSec. It starts where the embedding puts it (direction from the star,
 *  at orbitRadius) and the whole cloud turns around the system's axis, so lumps, gaps and outliers persist
 *  and the distance to the star never changes. */
export function planetPosition(
  track: GalaxyTrack,
  system: GalaxySystem,
  tSec: number,
): [number, number, number] {
  const r = orbitRadius(track.orbit_r, system.size);
  const [vx, vy, vz] = offsetDir(track, system);
  const [kx, ky, kz] = systemAxis(system);
  const a = spinSpeed(track.orbit_r) * tSec;
  // Rodrigues rotation of v around k by a
  const c = Math.cos(a);
  const s = Math.sin(a);
  const dot = kx * vx + ky * vy + kz * vz;
  const x = vx * c + (ky * vz - kz * vy) * s + kx * dot * (1 - c);
  const y = vy * c + (kz * vx - kx * vz) * s + ky * dot * (1 - c);
  const z = vz * c + (kx * vy - ky * vx) * s + kz * dot * (1 - c);
  return [system.x + x * r, system.y + y * r, system.z + z * r];
}
