import { useMemo, useRef, useState, type ReactNode } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { PerformanceMonitor, Stars, Stats } from "@react-three/drei";
import { Bloom, EffectComposer } from "@react-three/postprocessing";
import { readToken } from "../lib/tokens";
import { hasWebGL } from "../lib/webgl";
import { useReducedMotion } from "../hooks/useReducedMotion";
import type { EngineView } from "../lib/engineView";
import type { GalaxyTrack } from "../types/galaxy";
import { GalaxyContext, type GalaxyIndex } from "./galaxyContext";
import { Systems } from "./Systems";
import { Planets } from "./Planets";
import { Belt } from "./Belt";
import { Comets } from "./Comets";
import { CameraRig } from "./CameraRig";
import { HoverLabel } from "./HoverLabel";
import { EngineFx, makePlanetScale } from "./EngineFx";
import { SceneBoundary } from "./SceneBoundary";
import { Labels } from "./Labels";
import { RouteLine } from "./RouteLine";
import "./scene.css";

export interface GalaxySceneProps {
  view: EngineView;
  frozen: boolean;
  follow: boolean;
  routeMode: boolean;
  onSystemClick: (id: number) => void;
  onHoverTrack?: (t: GalaxyTrack | null) => void;
  /** Systems picked so far while choosing a route. */
  pendingRoute?: number[];
  children?: ReactNode;
}

/** Advances simulation time unless frozen (reconnecting) — frozen means motion stops, not the render loop. */
function SimClock({ time, frozen }: { time: React.MutableRefObject<number>; frozen: boolean }) {
  useFrame((_, dt) => {
    if (!frozen) time.current += Math.min(dt, 0.1);
  });
  return null;
}

export function GalaxyScene(props: GalaxySceneProps) {
  const { view, frozen, follow, routeMode, onSystemClick, onHoverTrack, children, pendingRoute = [] } = props;
  const reducedMotion = useReducedMotion();
  const time = useRef(0);
  const labelLayer = useRef<HTMLDivElement>(null);
  const [hovered, setHovered] = useState<GalaxyTrack | null>(null);
  const [focus, setFocus] = useState<{ systemId: number; nonce: number } | null>(null);
  const [quality, setQuality] = useState<"high" | "low">("high");
  // degrade in steps: resolution first, then glow/orbits/belts
  const [dpr, setDpr] = useState(1.5);
  const decline = () => (dpr > 1 ? setDpr((d) => Math.max(1, d - 0.25)) : setQuality("low"));
  const incline = () => (quality === "low" ? setQuality("high") : setDpr((d) => Math.min(1.5, d + 0.25)));
  const webgl = useMemo(() => hasWebGL(), []);
  const showStats = useMemo(() => new URLSearchParams(window.location.search).has("stats"), []);

  const { galaxy, snapshot } = view;
  const index: GalaxyIndex = useMemo(
    () => ({
      tracks: new Map(galaxy.tracks.map((t) => [t.id, t])),
      systems: new Map(galaxy.systems.map((s) => [s.id, s])),
      time,
      reducedMotion,
    }),
    [galaxy, reducedMotion],
  );
  const groups = useMemo(() => {
    const planets = new Map<number, GalaxyTrack[]>();
    const belts = new Map<number, GalaxyTrack[]>();
    const comets: GalaxyTrack[] = [];
    for (const t of galaxy.tracks) {
      if (t.role === "comet") comets.push(t);
      else if (t.role === "planet") planets.set(t.system_id, [...(planets.get(t.system_id) ?? []), t]);
      else if (t.role === "belt") belts.set(t.system_id, [...(belts.get(t.system_id) ?? []), t]);
    }
    return { planets, belts, comets };
  }, [galaxy.tracks]);
  const dimmed = useMemo(() => new Set(snapshot.blacklist), [snapshot.blacklist]);
  const planetScale = useMemo(() => makePlanetScale(view, reducedMotion), [view, reducedMotion]);

  if (!webgl) return <p className="no-webgl">This needs WebGL to draw the galaxy.</p>;

  const hover = (t: GalaxyTrack | null) => {
    setHovered(t);
    onHoverTrack?.(t);
  };
  const clickSystem = (id: number) => {
    if (!routeMode) setFocus({ systemId: id, nonce: Date.now() });
    onSystemClick(id);
  };

  return (
    <div className="galaxy-canvas">
      <SceneBoundary>
        <Canvas camera={{ position: [0, 16, 38], fov: 50, near: 0.1, far: 600 }} dpr={dpr} gl={{ antialias: false }}>
          <color attach="background" args={[readToken("--space")]} />
          <GalaxyContext.Provider value={index}>
            <SimClock time={time} frozen={frozen} />
            <Stars radius={180} depth={80} count={2500} factor={3} saturation={0} fade speed={reducedMotion ? 0 : 0.3} />
            <Systems
              systems={galaxy.systems}
              planetsBySystem={groups.planets}
              onSystemClick={clickSystem}
              routeMode={routeMode}
              showOrbits={quality === "high"}
            />
            {galaxy.systems.map((sys) => (
              <Planets
                key={sys.id}
                system={sys}
                planets={groups.planets.get(sys.id) ?? []}
                onHover={hover}
                dimmed={dimmed}
                scaleOf={planetScale}
              />
            ))}
            {quality === "high" &&
              galaxy.systems.map((sys) => <Belt key={sys.id} system={sys} tracks={groups.belts.get(sys.id) ?? []} />)}
            <Comets comets={groups.comets} onHover={hover} />
            <EngineFx view={view} />
            <RouteLine route={snapshot.route} pending={routeMode ? pendingRoute : []} />
            {children}
            <Labels layer={labelLayer} systems={galaxy.systems} planetsBySystem={groups.planets} nowPlayingId={snapshot.now_playing?.track_id ?? null} />
            <HoverLabel track={hovered} />
            <CameraRig focus={focus} follow={follow} followTrackId={snapshot.now_playing?.track_id ?? null} />
          </GalaxyContext.Provider>
          <PerformanceMonitor bounds={() => [45, 58]} onDecline={decline} onIncline={incline} flipflops={8} />
          {quality === "high" && (
            <EffectComposer multisampling={4}>
              <Bloom mipmapBlur resolutionScale={0.5} luminanceThreshold={0.6} luminanceSmoothing={0.2} intensity={0.6} />
            </EffectComposer>
          )}
          {showStats && <Stats className="fps-stats" />}
        </Canvas>
      </SceneBoundary>
      <div ref={labelLayer} className="label-layer" aria-hidden />
    </div>
  );
}
