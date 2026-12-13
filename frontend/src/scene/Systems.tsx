import { useMemo } from "react";
import { Line } from "@react-three/drei";
import * as THREE from "three";
import { hueToken } from "../lib/tokens";
import { orbitPose, orbitRadius } from "../lib/orbit";
import type { GalaxySystem, GalaxyTrack } from "../types/galaxy";

export const starRadius = (sys: GalaxySystem) => 0.34 + sys.size * 0.09;

/** Orbit hairline for one planet: the same tilted circle planetPosition walks. */
function orbitPoints(track: GalaxyTrack, sys: GalaxySystem): THREE.Vector3[] {
  const r = orbitRadius(track.orbit_r, sys.size);
  const pose = orbitPose(track.id);
  const pts: THREE.Vector3[] = [];
  const e = new THREE.Euler(pose.tiltX, 0, pose.tiltZ, "XYZ");
  for (let i = 0; i <= 64; i++) {
    const a = (i / 64) * Math.PI * 2;
    pts.push(new THREE.Vector3(Math.cos(a) * r, 0, Math.sin(a) * r).applyEuler(e).add(new THREE.Vector3(sys.x, sys.y, sys.z)));
  }
  return pts;
}

interface Props {
  systems: GalaxySystem[];
  planetsBySystem: Map<number, GalaxyTrack[]>;
  onSystemClick: (id: number) => void;
  routeMode: boolean;
  showOrbits: boolean;
}

export function Systems({ systems, planetsBySystem, onSystemClick, routeMode, showOrbits }: Props) {
  const rings = useMemo(
    () =>
      systems.map((sys) => ({
        sys,
        color: hueToken(sys.hue_index),
        lines: (planetsBySystem.get(sys.id) ?? []).map((t) => ({ id: t.id, pts: orbitPoints(t, sys) })),
      })),
    [systems, planetsBySystem],
  );

  return (
    <group>
      {rings.map(({ sys, color, lines }) => (
        <group key={sys.id}>
          <mesh
            position={[sys.x, sys.y, sys.z]}
            onClick={(e) => {
              e.stopPropagation();
              onSystemClick(sys.id);
            }}
            onPointerOver={() => (document.body.style.cursor = "pointer")}
            onPointerOut={() => (document.body.style.cursor = "")}
          >
            <sphereGeometry args={[starRadius(sys), 32, 32]} />
            <meshBasicMaterial color={new THREE.Color(color).multiplyScalar(2.2)} toneMapped={false} />
          </mesh>
          {/* soft halo so a star reads as a light source even without bloom */}
          <mesh position={[sys.x, sys.y, sys.z]}>
            <sphereGeometry args={[starRadius(sys) * 2.4, 24, 24]} />
            <meshBasicMaterial color={color} transparent opacity={routeMode ? 0.16 : 0.07} depthWrite={false} />
          </mesh>
          {showOrbits &&
            lines.map((l) => (
              <Line key={l.id} points={l.pts} color={color} lineWidth={0.6} transparent opacity={0.14} depthWrite={false} />
            ))}
        </group>
      ))}
    </group>
  );
}
