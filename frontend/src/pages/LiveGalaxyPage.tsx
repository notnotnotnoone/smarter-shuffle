import { useState } from "react";
import { GalaxyScene } from "../scene/GalaxyScene";
import { useLiveEngine } from "../hooks/useLiveEngine";
import { TopBar } from "../ui/TopBar";
import { DecisionLog } from "../ui/DecisionLog";
import { NextTrackPanel } from "../ui/NextTrackPanel";
import { EngineDrawer } from "../ui/EngineDrawer";
import { BackendOffline } from "../ui/BackendOffline";
import "../ui/overlays.css";

const MAX_ROUTE = 6;

/** / — the galaxy wired to the running engine. */
export function LiveGalaxyPage(_props: { onNavigate?: (path: string) => void }) {
  const { view, saveConfig, start, stop, setRoute, clearRoute, rebuild } = useLiveEngine();
  const [follow, setFollow] = useState(true);
  const [engineOpen, setEngineOpen] = useState(false);
  const [routeMode, setRouteMode] = useState(false);
  const [pending, setPending] = useState<number[]>([]);

  const { snapshot, galaxy } = view;
  const empty = galaxy.systems.length === 0;
  const exitRouteMode = () => {
    setRouteMode(false);
    setPending([]);
  };
  const pickSystem = (id: number) => {
    if (!routeMode) return;
    setPending((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < MAX_ROUTE ? [...p, id] : p));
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
        <BackendOffline reconnecting={snapshot.engine_state === "reconnecting"} />
        {empty && snapshot.engine_state !== "reconnecting" && (
          <p className="empty-note">No songs yet. Open Engine ⚙, add your Spotify keys and seed playlist, then Rebuild galaxy.</p>
        )}
        <DecisionLog decisions={view.decisions} events={snapshot.recent_events} />
        {!engineOpen && <NextTrackPanel decision={snapshot.last_decision} />}
        <EngineDrawer
          open={engineOpen}
          engineState={snapshot.engine_state}
          config={galaxy.config}
          logs={snapshot.logs}
          onSaveConfig={saveConfig}
          onStart={start}
          onStop={stop}
          onRebuild={rebuild}
          onClose={() => setEngineOpen(false)}
        />
        {!empty && (
          <section className="panel route-bar" aria-label="Route">
            {routeMode ? (
              <>
                <span className="caps">Pick 2–6 systems ({pending.length})</span>
                <button
                  type="button"
                  className="btn btn--go"
                  disabled={pending.length < 2}
                  onClick={() => {
                    setRoute(pending);
                    exitRouteMode();
                  }}
                >
                  Set route
                </button>
                <button type="button" className="btn btn--ghost" onClick={exitRouteMode}>Cancel</button>
              </>
            ) : (
              <>
                <button type="button" className="btn btn--ghost" onClick={() => setRouteMode(true)}>Plan route</button>
                {snapshot.route.active && (
                  <button type="button" className="btn btn--ghost" onClick={clearRoute}>Clear route</button>
                )}
              </>
            )}
          </section>
        )}
      </div>
    </>
  );
}
