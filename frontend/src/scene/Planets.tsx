import { useLayoutEffect, useMemo, useRef } from "react";
import { useFrame, type ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import { hueToken } from "../lib/tokens";
import { trackPosition } from "../lib/orbit";
import { useGalaxy } from "./galaxyContext";
import type { GalaxySystem, GalaxyTrack } from "../types/galaxy";

export const PLANET_SIZE = 0.16;

interface Props {
  system: GalaxySystem;
  planets: GalaxyTrack[];
  onHover: (t: GalaxyTrack | null) => void;
  /** Per-track size multiplier and opacity, set by engine effects (Task 6). */
  scaleOf?: (id: string) => number;
  dimmed?: Set<string>;
}

const dummy = new THREE.Object3D();

/** All planets of one system in a single instanced mesh, moved along their orbits every frame. */
export function Planets({ system, planets, onHover, scaleOf, dimmed }: Props) {
  const ref = useRef<THREE.InstancedMesh>(null);
  const { systems, time } = useGalaxy();
  const color = useMemo(() => new THREE.Color(hueToken(system.hue_index)).multiplyScalar(1.25), [system.hue_index]);
  const faint = useMemo(() => color.clone().multiplyScalar(0.22), [color]);

  useLayoutEffect(() => {
    const mesh = ref.current;
    if (!mesh) return;
    planets.forEach((p, i) => mesh.setColorAt(i, dimmed?.has(p.id) ? faint : color));
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  }, [planets, color, faint, dimmed]);

  useFrame(() => {
    const mesh = ref.current;
    if (!mesh) return;
    const t = time.current;
    planets.forEach((p, i) => {
      const [x, y, z] = trackPosition(p, systems, t);
      dummy.position.set(x, y, z);
      dummy.scale.setScalar(scaleOf ? scaleOf(p.id) : 1);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.computeBoundingSphere();
  });

  const hover = (e: ThreeEvent<PointerEvent>) => {
    e.stopPropagation();
    if (e.instanceId !== undefined) onHover(planets[e.instanceId] ?? null);
  };

  if (planets.length === 0) return null;
  return (
    <instancedMesh
      key={planets.length}
      ref={ref}
      args={[undefined, undefined, planets.length]}
      onPointerMove={hover}
      onPointerOut={() => onHover(null)}
    >
      <sphereGeometry args={[PLANET_SIZE, 12, 12]} />
      <meshBasicMaterial toneMapped={false} />
    </instancedMesh>
  );
}
