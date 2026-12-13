import { useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Html } from "@react-three/drei";
import * as THREE from "three";
import { trackPosition } from "../lib/orbit";
import { useGalaxy } from "./galaxyContext";
import type { GalaxyTrack } from "../types/galaxy";

/** Title / artist / system label that follows the hovered planet. */
export function HoverLabel({ track }: { track: GalaxyTrack | null }) {
  const ref = useRef<THREE.Group>(null);
  const { systems, time } = useGalaxy();

  useFrame(() => {
    if (!ref.current || !track) return;
    const [x, y, z] = trackPosition(track, systems, time.current);
    ref.current.position.set(x, y, z);
  });

  if (!track) return null;
  const sys = systems.get(track.system_id);
  return (
    <group ref={ref}>
      <Html style={{ pointerEvents: "none" }} zIndexRange={[20, 0]}>
        <div className="hover-label">
          <div className="hover-label__title">{track.title}</div>
          <div className="hover-label__artist">{track.artist}</div>
          {sys && <div className="hover-label__system">{track.role === "comet" ? "comet · between systems" : `${sys.label} system`}</div>}
        </div>
      </Html>
    </group>
  );
}
