import { useState } from "react";
import { GalaxyScene } from "../scene/GalaxyScene";
import { usePlaygroundEngine, type MockSize } from "../hooks/usePlaygroundEngine";
import { TopBar } from "../ui/TopBar";
import { DecisionLog } from "../ui/DecisionLog";
import { NextTrackPanel } from "../ui/NextTrackPanel";
import { EngineDrawer } from "../ui/EngineDrawer";
import { PlaygroundControls } from "../ui/PlaygroundControls";
import "../ui/overlays.css";

const MAX_ROUTE = 6;

/** /playground — the whole galaxy on mock data, with controls and demo autoplay. */
export function PlaygroundPage(_props: { onNavigate?: (path: string) => void }) {
  const [size, setSize] = useState<MockSize>("normal");
  const { view, run, rebuild, autoplay, setAutoplay } = usePlaygroundEngine(size);
  const [follow, setFollow] = useState(true);
  const [engineOpen, setEngineOpen] = useState(false);
  const [routeMode, setRouteMode] = useState(false);
  const [pending, setPending] = useState<number[]>([]);

  const { snapshot, galaxy } = view;
  const empty = galaxy.systems.length === 0;

  const pickSystem = (id: number) => {
    if (!routeMode) return;
    setPending((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < MAX_ROUTE ? [...p, id] : p));
  };
  const exitRouteMode = () => {
    setRouteMode(false);
    setPending([]);
  };

  return (
    <>
      <GalaxyScene
        view={view}
        frozen={snapshot.engine_state === "reconnecting"}
        follow={follow}
        routeMode={routeMode}
        pendingRoute={pending}
        onSystemClick={pickSystem}
      />
      <div className="overlay-root">
        <TopBar
          status={snapshot.engine_state}
          nowPlaying={snapshot.now_playing}
          follow={follow}
          onToggleFollow={() => setFollow((f) => !f)}
          onOpenEngine={() => setEngineOpen((o) => !o)}
        />
        {empty && <p className="empty-note">No songs embedded yet — start the engine.</p>}
        <DecisionLog decisions={view.decisions} events={snapshot.recent_events} />
        {!engineOpen && <NextTrackPanel decision={snapshot.last_decision} />}
        <EngineDrawer
          open={engineOpen}
          engineState={snapshot.engine_state}
          config={galaxy.config}
          logs={snapshot.logs}
          onSaveConfig={() => {}}
          onStart={() => run({ t: "status", status: "running" })}
          onStop={() => run({ t: "status", status: "idle" })}
          onRebuild={rebuild}
          onClose={() => setEngineOpen(false)}
        />
        <PlaygroundControls
          run={run}
          size={size}
          onSize={(s) => {
            exitRouteMode();
            setSize(s);
          }}
          status={snapshot.engine_state}
          autoplay={autoplay}
          onAutoplay={setAutoplay}
          routeMode={routeMode}
          pending={pending}
          onRouteMode={(on) => (on ? setRouteMode(true) : exitRouteMode())}
          onSetRoute={() => {
            run({ t: "route", system_ids: pending });
            exitRouteMode();
          }}
          onClearRoute={() => {
            run({ t: "clear_route" });
            exitRouteMode();
          }}
        />
      </div>
    </>
  );
}
