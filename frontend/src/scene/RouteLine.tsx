import { useMemo } from "react";
import { Billboard, Line } from "@react-three/drei";
import { readToken } from "../lib/tokens";
import { useGalaxy } from "./galaxyContext";
import { starRadius } from "./Systems";
import type { RouteState } from "../types/galaxy";

/** Dotted route through the chosen systems' stars; the current step's star gets a ring. Pending picks show while choosing. */
export function RouteLine({ route, pending }: { route: RouteState; pending: number[] }) {
  const { systems } = useGalaxy();
  const color = useMemo(() => readToken("--accent-wild"), []);
  const ids = route.active ? route.system_ids : pending;
  const stops = ids.map((id) => systems.get(id)).filter((s): s is NonNullable<typeof s> => !!s);
  if (stops.length === 0) return null;
  const current = route.active ? systems.get(route.system_ids[route.step_idx]) : undefined;

  return (
    <group>
      {stops.length >= 2 && (
        <Line
          points={stops.map((s) => [s.x, s.y, s.z] as [number, number, number])}
          color={color}
          lineWidth={1.4}
          dashed
          dashSize={0.6}
          gapSize={0.45}
          transparent
          opacity={route.active ? 0.8 : 0.45}
        />
      )}
      {stops.map((s, i) => (
        <Billboard key={`${s.id}-${i}`} position={[s.x, s.y, s.z]}>
          <mesh>
            <ringGeometry args={[starRadius(s) * 1.9, starRadius(s) * 1.9 + (current?.id === s.id ? 0.16 : 0.06), 48]} />
            <meshBasicMaterial color={color} transparent opacity={current?.id === s.id ? 1 : 0.55} toneMapped={false} />
          </mesh>
        </Billboard>
      ))}
    </group>
  );
}
