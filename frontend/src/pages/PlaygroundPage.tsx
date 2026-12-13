import { useMemo, useRef, useState } from "react";
import { GalaxyScene } from "../scene/GalaxyScene";
import { generateMockGalaxy } from "../lib/mockGalaxy";
import { initialView, reduce, type EngineView } from "../lib/engineView";
import { createMockEngine, type MockAction } from "../lib/mockEngine";

// Temporary wiring (Task 6) with throwaway buttons; replaced by the full playground in Task 8.
export function PlaygroundPage(_props: { onNavigate?: (path: string) => void }) {
  const galaxy = useMemo(() => generateMockGalaxy({ seed: 1, size: "normal" }), []);
  const engine = useMemo(() => createMockEngine(galaxy, 9), [galaxy]);
  const [view, setView] = useState<EngineView>(() => initialView(galaxy));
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
      <GalaxyScene view={view} frozen={false} follow={true} routeMode={false} onSystemClick={() => {}} />
      <div style={{ position: "fixed", left: 8, bottom: 8, display: "flex", gap: 4 }}>
        {actions.map(([label, a]) => (
          <button key={label} data-act={label} onClick={() => run(a)}>{label}</button>
        ))}
      </div>
    </>
  );
}
