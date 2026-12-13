import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Billboard, Line } from "@react-three/drei";
import type { Line2 } from "three-stdlib";
import * as THREE from "three";
import { readToken } from "../lib/tokens";
import { trackPosition } from "../lib/orbit";
import { useGalaxy, type GalaxyIndex } from "./galaxyContext";
import type { EngineView, SceneEffect } from "../lib/engineView";

export const EFFECT_LIFE_MS = 2500;

const posOf = (g: GalaxyIndex, id: string | undefined): [number, number, number] | null => {
  const t = id ? g.tracks.get(id) : undefined;
  return t ? trackPosition(t, g.systems, g.time.current) : null;
};
const age = (e: SceneEffect) => performance.now() - e.startedAt;

/** Size multiplier for a planet given the current engine state; read every frame by Planets. */
export function makePlanetScale(view: EngineView, reducedMotion: boolean) {
  const playing = view.snapshot.now_playing?.track_id;
  const added = view.effects.filter((e) => e.kind === "added");
  const cands = view.effects.filter((e) => e.kind === "candidates");
  return (id: string) => {
    if (id === playing) return 1.6;
    for (const e of added) {
      if (e.track_ids.includes(id) && !reducedMotion) return Math.min(1, age(e) / 600);
    }
    for (const e of cands) {
      if (e.track_ids.includes(id) && age(e) < EFFECT_LIFE_MS) return 1.3;
    }
    return 1;
  };
}

/** A thick line whose points are recomputed every frame (planets move). */
function LiveLine({ points, color, opacity = 1, width = 2 }: {
  points: (g: GalaxyIndex) => Array<[number, number, number]> | null;
  color: string;
  opacity?: number;
  width?: number;
}) {
  const g = useGalaxy();
  const ref = useRef<Line2>(null);
  useFrame(() => {
    const line = ref.current;
    if (!line) return;
    const pts = points(g);
    line.visible = !!pts && pts.length >= 2;
    if (!line.visible) return;
    line.geometry.setPositions(pts!.flat());
    line.computeLineDistances();
  });
  return (
    <Line
      ref={ref}
      points={[[0, 0, 0], [0, 0, 0.001]]}
      color={color}
      lineWidth={width}
      transparent
      opacity={opacity}
      depthWrite={false}
      toneMapped={false}
    />
  );
}

/** Billboarded ring that follows a track or system; scale/opacity driven by `anim(ageMs)`. */
function Ring({ at, color, radius, anim, width = 0.06 }: {
  at: (g: GalaxyIndex) => [number, number, number] | null;
  color: string;
  radius: number;
  width?: number;
  anim: () => { scale: number; opacity: number } | null;
}) {
  const g = useGalaxy();
  const group = useRef<THREE.Group>(null);
  const mat = useRef<THREE.MeshBasicMaterial>(null);
  useFrame(() => {
    const p = at(g);
    const a = anim();
    if (!group.current || !mat.current) return;
    group.current.visible = !!p && !!a;
    if (!p || !a) return;
    group.current.position.set(p[0], p[1], p[2]);
    group.current.scale.setScalar(a.scale);
    mat.current.opacity = a.opacity;
  });
  return (
    <group ref={group}>
      <Billboard>
        <mesh>
          <ringGeometry args={[radius, radius + width, 64]} />
          <meshBasicMaterial ref={mat} color={color} transparent depthWrite={false} toneMapped={false} side={THREE.DoubleSide} />
        </mesh>
      </Billboard>
    </group>
  );
}

function Effect({ e }: { e: SceneEffect }) {
  const { reducedMotion, tracks, systems } = useGalaxy();
  const colors = useMemo(
    () => ({
      live: readToken("--accent-live"),
      reject: readToken("--accent-reject"),
      push: readToken("--accent-push"),
      pull: readToken("--accent-pull"),
      ink: readToken("--ink"),
    }),
    [],
  );
  const alive = () => age(e) < EFFECT_LIFE_MS;
  const k = () => Math.min(1, age(e) / EFFECT_LIFE_MS);
  const sysCenter = (g: GalaxyIndex): [number, number, number] | null => {
    const t = tracks.get(e.track_ids[0]);
    const s = t ? systems.get(t.system_id) : undefined;
    return s ? [s.x, s.y, s.z] : posOf(g, e.track_ids[0]);
  };
  const sysSize = (() => {
    const t = tracks.get(e.track_ids[0]);
    return (t && systems.get(t.system_id)?.size) || 3;
  })();

  switch (e.kind) {
    case "candidates":
      return (
        <>
          {e.track_ids.map((id) => (
            <Ring
              key={id}
              at={(g) => posOf(g, id)}
              color={colors.ink}
              radius={0.36}
              width={0.05}
              anim={() => {
                if (!alive()) return null;
                const pulse = reducedMotion ? 1 : 1 + 0.25 * Math.sin(age(e) / 120);
                return { scale: pulse, opacity: 0.85 * (1 - k() * 0.6) };
              }}
            />
          ))}
        </>
      );
    case "beam":
      return (
        <LiveLine
          color={colors.live}
          width={2.5}
          points={(g) => {
            if (!alive()) return null;
            const a = posOf(g, e.from_track_id);
            const b = posOf(g, e.track_ids[0]);
            if (!a || !b) return null;
            const grow = reducedMotion ? 1 : Math.min(1, age(e) / 600);
            return [a, [a[0] + (b[0] - a[0]) * grow, a[1] + (b[1] - a[1]) * grow, a[2] + (b[2] - a[2]) * grow]];
          }}
        />
      );
    case "push":
    case "pull":
    case "reject": {
      if (reducedMotion) return null;
      const color = e.kind === "reject" ? colors.reject : e.kind === "pull" ? colors.pull : colors.push;
      const life = e.kind === "reject" ? 900 : 1600;
      return (
        <>
          {[0, 1, 2].map((i) => (
            <Ring
              key={i}
              at={sysCenter}
              color={color}
              radius={sysSize * 0.5}
              width={e.kind === "reject" ? 0.14 : 0.05}
              anim={() => {
                const t = (age(e) - i * 180) / life;
                if (t < 0 || t > 1) return null;
                const scale = e.kind === "pull" ? 2.6 - 1.8 * t : 0.6 + 2.2 * t;
                return { scale, opacity: (1 - t) * (e.kind === "reject" ? 1 : 0.6) };
              }}
            />
          ))}
        </>
      );
    }
    case "added":
      return null; // handled by planet scale-in
  }
}

/** Every engine moment from spec §3, drawn on top of the galaxy. */
export function EngineFx({ view }: { view: EngineView }) {
  const colors = useMemo(() => ({ wild: readToken("--accent-wild"), ink: readToken("--ink"), live: readToken("--accent-live") }), []);
  const playing = view.snapshot.now_playing?.track_id;
  const history = view.history;
  const wild = view.snapshot.last_decision?.chosen.wildcard ? view.snapshot.last_decision.chosen.track_id : null;

  return (
    <group>
      {view.effects.map((e) => (
        <Effect key={e.id} e={e} />
      ))}
      {/* play history: a trail hopping planet to planet */}
      <LiveLine
        color={colors.ink}
        opacity={0.4}
        width={1.5}
        points={(g) => {
          const pts = history.map((id) => posOf(g, id)).filter((p): p is [number, number, number] => !!p);
          return pts.length >= 2 ? pts : null;
        }}
      />
      {playing && (
        <Ring at={(g) => posOf(g, playing)} color={colors.live} radius={0.42} width={0.05} anim={() => ({ scale: 1, opacity: 0.95 })} />
      )}
      {wild && (
        <Ring at={(g) => posOf(g, wild)} color={colors.wild} radius={0.55} width={0.08} anim={() => ({ scale: 1, opacity: 0.95 })} />
      )}
    </group>
  );
}
