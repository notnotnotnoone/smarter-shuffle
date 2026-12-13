import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { hueToken } from "../lib/tokens";
import { trackPosition } from "../lib/orbit";
import { useGalaxy } from "./galaxyContext";
import type { GalaxySystem, GalaxyTrack } from "../types/galaxy";

/** Songs past the planet limit: a dim particle belt around the system. */
export function Belt({ system, tracks }: { system: GalaxySystem; tracks: GalaxyTrack[] }) {
  const ref = useRef<THREE.BufferGeometry>(null);
  const { systems, time } = useGalaxy();
  const positions = useMemo(() => new Float32Array(tracks.length * 3), [tracks.length]);
  const color = useMemo(() => hueToken(system.hue_index), [system.hue_index]);

  useFrame(() => {
    const g = ref.current;
    if (!g) return;
    const t = time.current;
    tracks.forEach((tr, i) => {
      const [x, y, z] = trackPosition(tr, systems, t);
      positions[i * 3] = x;
      positions[i * 3 + 1] = y;
      positions[i * 3 + 2] = z;
    });
    g.attributes.position.needsUpdate = true;
    g.computeBoundingSphere();
  });

  if (tracks.length === 0) return null;
  return (
    <points>
      <bufferGeometry ref={ref}>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <pointsMaterial color={color} size={0.06} sizeAttenuation transparent opacity={0.35} depthWrite={false} />
    </points>
  );
}
