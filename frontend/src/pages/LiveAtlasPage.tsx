import React, { useState } from "react";
import { EngineDrawer } from "../components/EngineDrawer";
import { FlightPathControls } from "../components/FlightPathControls";
import { StatusEngineBar } from "../components/StatusEngineBar";
import { TasteMapCanvas } from "../components/TasteMapCanvas";
import { TelemetryRail } from "../components/TelemetryRail";
import { useAtlasSocket } from "../hooks/useAtlasSocket";
import type { Point2D } from "../types/atlas";

interface LiveAtlasPageProps {
  onNavigate: (path: string) => void;
}

export const LiveAtlasPage: React.FC<LiveAtlasPageProps> = ({ onNavigate }) => {
  const {
    galaxy,
    state,
    activePulse,
    saveConfig,
    startEngine,
    stopEngine,
    commitFlightPath,
    clearFlightPath,
  } = useAtlasSocket();

  const [drawMode, setDrawMode] = useState(false);
  const [steps, setSteps] = useState(6);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const handleCommitPath = (rawPoints: Point2D[]) => {
    setDrawMode(false);
    commitFlightPath(rawPoints, steps);
  };

  return (
    <div style={{ position: "relative", width: "100%", height: "100%", overflow: "hidden" }}>
      <TasteMapCanvas
        tracks={galaxy.tracks}
        spheres={galaxy.spheres}
        magnet={state.magnet_2d}
        rocchioPull={state.rocchio_pull_2d}
        flightPath={state.flight_path}
        candidates={state.candidates}
        activePulse={activePulse}
        drawMode={drawMode}
        steps={steps}
        onCommitPath={handleCommitPath}
      />

      <div style={{ position: "absolute", top: 16, left: 16, zIndex: 10 }}>
        <StatusEngineBar
          engineState={state.engine_state}
          nowPlaying={state.now_playing}
          drawerOpen={drawerOpen}
          onToggleDrawer={() => setDrawerOpen((v) => !v)}
          rightSlot={
            <button
              type="button"
              className="hw-key"
              style={{ ["--kc" as string]: "var(--spec-8)" }}
              onClick={() => onNavigate("/playground")}
            >
              PLAYGROUND
              <span className="cap">↗</span>
            </button>
          }
        />
        <EngineDrawer
          open={drawerOpen}
          engineState={state.engine_state}
          config={galaxy.config}
          logs={state.logs}
          onSaveConfig={saveConfig}
          onStart={startEngine}
          onStop={stopEngine}
          onClose={() => setDrawerOpen(false)}
        />
      </div>

      <div style={{ position: "absolute", top: 16, right: 16, zIndex: 10 }}>
        <TelemetryRail
          candidates={state.candidates}
          recentEvents={state.recent_events}
          lastReason={state.last_reason}
        />
      </div>

      <div style={{ position: "absolute", bottom: 16, left: 16, zIndex: 10 }}>
        <FlightPathControls
          drawMode={drawMode}
          steps={steps}
          flightPath={state.flight_path}
          onToggleDraw={() => setDrawMode((v) => !v)}
          onStepsChange={setSteps}
          onClearPath={clearFlightPath}
        />
      </div>
    </div>
  );
};
