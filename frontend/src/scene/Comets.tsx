import { useMemo, useRef } from "react";
import { useFrame, type ThreeEvent } from "@react-three/fiber";
import * as THREE from "three";
import { readToken } from "../lib/tokens";
import { trackPosition } from "../lib/orbit";
import { useGalaxy } from "./galaxyContext";
import type { GalaxyTrack } from "../types/galaxy";

const dummy = new THREE.Object3D();
const prev = new THREE.Vector3();

/** Bridge songs travelling between two systems; stretched along their direction of travel. */
export function Comets({ comets, onHover }: { comets: GalaxyTrack[]; onHover: (t: GalaxyTrack | null) => void }) {
  const ref = useRef<THREE.InstancedMesh>(null);
  const { systems, time } = useGalaxy();
  const color = useMemo(() => new THREE.Color(readToken("--ink")).multiplyScalar(1.4), []);

  useFrame(() => {
    const mesh = ref.current;
    if (!mesh) return;
    const t = time.current;
    comets.forEach((c, i) => {
      const [x, y, z] = trackPosition(c, systems, t);
      const [px, py, pz] = trackPosition(c, systems, t - 0.4);
      prev.set(px, py, pz);
      dummy.position.set(x, y, z);
      dummy.lookAt(prev);
      dummy.scale.set(1, 1, 3.2);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.computeBoundingSphere();
  });

  if (comets.length === 0) return null;
  return (
    <instancedMesh
      ref={ref}
      args={[undefined, undefined, comets.length]}
      onPointerMove={(e: ThreeEvent<PointerEvent>) => {
        e.stopPropagation();
        if (e.instanceId !== undefined) onHover(comets[e.instanceId] ?? null);
      }}
      onPointerOut={() => onHover(null)}
    >
      <sphereGeometry args={[0.07, 8, 8]} />
      <meshBasicMaterial color={color} toneMapped={false} />
    </instancedMesh>
  );
}
