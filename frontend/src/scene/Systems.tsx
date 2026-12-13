import { useEffect, useMemo } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { hueToken } from "../lib/tokens";
import { planetPosition, spinSpeed } from "../lib/orbit";
import { useGalaxy } from "./galaxyContext";
import type { GalaxySystem, GalaxyTrack } from "../types/galaxy";

export const starRadius = (sys: GalaxySystem) => 0.3 + sys.size * 0.07;

/** Each planet draws a short fading arc of where it has just been (how far it turns in TRAIL_RAD). */
const TRAIL_RAD = 0.55;
const TRAIL_SEGS = 10;

/** Faint motion trails for one system's planets: one LineSegments, updated in place each frame. */
function Trails({ sys, planets, color }: { sys: GalaxySystem; planets: GalaxyTrack[]; color: string }) {
  const { time } = useGalaxy();
  const geo = useMemo(() => {
    const g = new THREE.BufferGeometry();
    const n = planets.length * TRAIL_SEGS * 2;
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
    // fade from the planet (bright) to the tail (dark)
    const col = new Float32Array(n * 3);
    const base = new THREE.Color(color);
    for (let p = 0; p < planets.length; p++)
      for (let s = 0; s < TRAIL_SEGS; s++)
        for (let e = 0; e < 2; e++) {
          const k = 1 - (s + e) / TRAIL_SEGS;
          const i = ((p * TRAIL_SEGS + s) * 2 + e) * 3;
          col[i] = base.r * k;
          col[i + 1] = base.g * k;
          col[i + 2] = base.b * k;
        }
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    return g;
  }, [planets, color]);
  useEffect(() => () => geo.dispose(), [geo]);

  useFrame(() => {
    const pos = geo.getAttribute("position") as THREE.BufferAttribute;
    const arr = pos.array as Float32Array;
    const t = time.current;
    let i = 0;
    for (const p of planets) {
      const dt = TRAIL_RAD / spinSpeed(p.orbit_r) / TRAIL_SEGS;
      let prev = planetPosition(p, sys, t);
      for (let s = 0; s < TRAIL_SEGS; s++) {
        const next = planetPosition(p, sys, t - (s + 1) * dt);
        arr[i++] = prev[0]; arr[i++] = prev[1]; arr[i++] = prev[2];
        arr[i++] = next[0]; arr[i++] = next[1]; arr[i++] = next[2];
        prev = next;
      }
    }
    pos.needsUpdate = true;
  });

  return (
    <lineSegments geometry={geo} frustumCulled={false}>
      <lineBasicMaterial vertexColors transparent opacity={0.35} depthWrite={false} blending={THREE.AdditiveBlending} />
    </lineSegments>
  );
}

interface Props {
  systems: GalaxySystem[];
  planetsBySystem: Map<number, GalaxyTrack[]>;
  onSystemClick: (id: number) => void;
  routeMode: boolean;
  showOrbits: boolean;
}

export function Systems({ systems, planetsBySystem, onSystemClick, routeMode, showOrbits }: Props) {
  return (
    <group>
      {systems.map((sys) => {
        const color = hueToken(sys.hue_index);
        return (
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
              <meshBasicMaterial color={new THREE.Color(color).lerp(new THREE.Color("#ffffff"), 0.35)} toneMapped={false} />
            </mesh>
            {/* faint halo so a star reads as a light source; brighter while picking a route */}
            <mesh position={[sys.x, sys.y, sys.z]}>
              <sphereGeometry args={[starRadius(sys) * 1.8, 24, 24]} />
              <meshBasicMaterial color={color} transparent opacity={routeMode ? 0.14 : 0.025} depthWrite={false} />
            </mesh>
            {showOrbits && <Trails sys={sys} planets={planetsBySystem.get(sys.id) ?? []} color={color} />}
          </group>
        );
      })}
    </group>
  );
}
