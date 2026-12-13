import { useMemo, useRef, useState } from "react";
import { GalaxyScene } from "../scene/GalaxyScene";
import { generateMockGalaxy } from "../lib/mockGalaxy";
import { initialView, reduce, type EngineView } from "../lib/engineView";
import { createMockEngine, type MockAction } from "../lib/mockEngine";
import { TopBar } from "../ui/TopBar";
import { DecisionLog } from "../ui/DecisionLog";
import { NextTrackPanel } from "../ui/NextTrackPanel";
import { EngineDrawer } from "../ui/EngineDrawer";
import "../ui/overlays.css";

// Temporary wiring (Task 6) with throwaway buttons; replaced by the full playground in Task 8.
export function PlaygroundPage(_props: { onNavigate?: (path: string) => void }) {
  const galaxy = useMemo(() => generateMockGalaxy({ seed: 1, size: "normal" }), []);
  const engine = useMemo(() => createMockEngine(galaxy, 9), [galaxy]);
  const [view, setView] = useState<EngineView>(() => initialView(galaxy));
  const [follow, setFollow] = useState(true);
  const [engineOpen, setEngineOpen] = useState(false);
  const viewRef = useRef(view);
  viewRef.current = view;
  (window as unknown as { __view: EngineView }).__view = view;
  const run = (a: MockAction) => {
    let v = viewRef.current;
    for (const m of engine.run(a, v)) v = reduce(v, m, performance.now());
    viewRef.current = v;
    setView(v);
  };
  const actions: Array<[string, MockAction]> = [
    ["play", { t: "play" }], ["decide", { t: "decide" }], ["wild", { t: "decide", wildcard: true }],
    ["skip", { t: "skip", early: true }], ["like", { t: "like" }], ["dislike", { t: "dislike" }],
    ["hop", { t: "hop" }], ["new", { t: "new_planet" }], ["route", { t: "route", system_ids: [0, 2, 4] }],
  ];
  return (
    <>
      <GalaxyScene view={view} frozen={false} follow={follow} routeMode={false} onSystemClick={() => {}} />
      <div className="overlay-root">
        <TopBar status={view.snapshot.engine_state} nowPlaying={view.snapshot.now_playing} follow={follow}
          onToggleFollow={() => setFollow((f) => !f)} onOpenEngine={() => setEngineOpen((o) => !o)} />
        <DecisionLog decisions={view.decisions} events={view.snapshot.recent_events} />
        {!engineOpen && <NextTrackPanel decision={view.snapshot.last_decision} />}
        <EngineDrawer open={engineOpen} engineState={view.snapshot.engine_state} config={view.galaxy.config}
          logs={view.snapshot.logs} onSaveConfig={() => {}} onStart={() => run({ t: "status", status: "running" })}
          onStop={() => run({ t: "status", status: "idle" })} onRebuild={() => {}} onClose={() => setEngineOpen(false)} />
      </div>
      <div style={{ position: "fixed", right: 8, bottom: 8, display: "flex", gap: 4 }}>
        {actions.map(([label, a]) => (
          <button key={label} data-act={label} onClick={() => run(a)}>{label}</button>
        ))}
      </div>
    </>
  );
}
