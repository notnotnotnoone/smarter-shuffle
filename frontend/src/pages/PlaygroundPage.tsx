import React, { useEffect, useMemo, useState } from "react";
import { EngineDrawer } from "../components/EngineDrawer";
import { FlightPathControls } from "../components/FlightPathControls";
import { StatusEngineBar } from "../components/StatusEngineBar";
import { TasteMapCanvas, type PulseEffect } from "../components/TasteMapCanvas";
import { TelemetryRail } from "../components/TelemetryRail";
import { resamplePolyline } from "../lib/geometry";
import {
  buildDemoFlightPath,
  buildInitialMockState,
  buildMockGalaxy,
  computeMockCandidates,
} from "../lib/mockTelemetry";
import type { AtlasState, Point2D, RewardEvent } from "../types/atlas";

interface PlaygroundPageProps {
  onNavigate: (path: string) => void;
}

export const PlaygroundPage: React.FC<PlaygroundPageProps> = ({ onNavigate }) => {
  const galaxy = useMemo(() => buildMockGalaxy(), []);
  const [state, setState] = useState<AtlasState>(() => buildInitialMockState(galaxy));
  const [drawMode, setDrawMode] = useState(false);
  const [steps, setSteps] = useState(6);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [activePulse, setActivePulse] = useState<PulseEffect | null>(null);

  // Tick mock playback bar smoothly
  useEffect(() => {
    const id = window.setInterval(() => {
      setState((prev) => {
        if (prev.engine_state !== "running" || !prev.now_playing) return prev;
        const nextMs = prev.now_playing.progress_ms + 1000;
        return {
          ...prev,
          now_playing: {
            ...prev.now_playing,
            progress_ms: nextMs >= prev.now_playing.duration_ms ? 0 : nextMs,
          },
        };
      });
    }, 1000);
    return () => window.clearInterval(id);
  }, []);

  const handleCommitPath = (rawPoints: Point2D[], waypoints: Point2D[]) => {
    const first = waypoints[0] ?? state.magnet_2d;
    const blended = {
      x: first.x * 0.7 + state.magnet_2d.x * 0.3,
      y: first.y * 0.7 + state.magnet_2d.y * 0.3,
    };
    const cands = computeMockCandidates(blended, galaxy.tracks, false);
    const chosen = cands.find((c) => c.chosen);

    setDrawMode(false);
    setState((prev) => ({
      ...prev,
      magnet_2d: blended,
      flight_path: {
        active: true,
        raw_points: rawPoints,
        waypoints,
        steps: waypoints.length,
        step_idx: 0,
      },
      candidates: cands,
      last_reason: chosen
        ? `Path plotted (${waypoints.length} steps). Aiming at ${chosen.title} (cos ${chosen.cosine.toFixed(2)}).`
        : prev.last_reason,
      logs: [...prev.logs, `[PATH] New ${waypoints.length}-step flight path committed.`],
    }));
  };

  const handleStepsChange = (nextSteps: number) => {
    setSteps(nextSteps);
    setState((prev) => {
      if (!prev.flight_path.active || prev.flight_path.raw_points.length < 2) return prev;
      const waypoints = resamplePolyline(prev.flight_path.raw_points, nextSteps);
      const stepIdx = Math.min(prev.flight_path.step_idx, nextSteps - 1);
      return {
        ...prev,
        flight_path: {
          ...prev.flight_path,
          steps: nextSteps,
          waypoints,
          step_idx: stepIdx,
        },
      };
    });
  };

  const handleClearPath = () => {
    setState((prev) => ({
      ...prev,
      flight_path: { active: false, raw_points: [], waypoints: [], steps, step_idx: 0 },
      logs: [...prev.logs, "[PATH] Cleared — returned to pure Rocchio drift."],
    }));
  };

  const simulateLike = () => {
    const chosen = state.candidates.find((c) => c.chosen) ?? state.candidates[0];
    if (!chosen) return;
    const newMagnet = {
      x: state.magnet_2d.x * 0.45 + chosen.x * 0.55,
      y: state.magnet_2d.y * 0.45 + chosen.y * 0.55,
    };
    const ev: RewardEvent = {
      id: `sim_like_${Date.now()}`,
      track_id: chosen.id,
      title: chosen.title,
      artist: chosen.artist,
      reward: 2.5,
      kind: "like",
      x: chosen.x,
      y: chosen.y,
      ts: Date.now(),
    };
    setActivePulse({ id: ev.id, x: chosen.x, y: chosen.y, kind: "like", startedAt: performance.now() });
    const nextCands = computeMockCandidates(newMagnet, galaxy.tracks, false);
    setState((prev) => ({
      ...prev,
      magnet_2d: newMagnet,
      rocchio_pull_2d: { x: chosen.x, y: chosen.y },
      candidates: nextCands,
      recent_events: [ev, ...prev.recent_events].slice(0, 8),
      last_reason: `+2.5 Phone Like on ${chosen.title} yanked magnet toward [${chosen.x.toFixed(2)}, ${chosen.y.toFixed(2)}].`,
      logs: [...prev.logs, `[PHONE +2.5] Liked ${chosen.title} — magnet pulled.`],
    }));
  };

  const simulateNuclear = () => {
    const chosen = state.candidates.find((c) => c.chosen) ?? state.candidates[0];
    if (!chosen) return;
    const dx = state.magnet_2d.x - chosen.x;
    const dy = state.magnet_2d.y - chosen.y;
    const norm = Math.hypot(dx, dy) || 1;
    const repelled = {
      x: Math.max(-0.85, Math.min(0.85, state.magnet_2d.x + (dx / norm) * 0.35)),
      y: Math.max(-0.85, Math.min(0.85, state.magnet_2d.y + (dy / norm) * 0.35)),
    };
    const ev: RewardEvent = {
      id: `sim_nuke_${Date.now()}`,
      track_id: chosen.id,
      title: chosen.title,
      artist: chosen.artist,
      reward: -2.5,
      kind: "nuclear",
      x: chosen.x,
      y: chosen.y,
      ts: Date.now(),
    };
    setActivePulse({
      id: ev.id,
      x: chosen.x,
      y: chosen.y,
      kind: "nuclear",
      startedAt: performance.now(),
    });
    const nextCands = computeMockCandidates(repelled, galaxy.tracks, false);
    setState((prev) => ({
      ...prev,
      magnet_2d: repelled,
      rocchio_pull_2d: repelled,
      candidates: nextCands,
      recent_events: [ev, ...prev.recent_events].slice(0, 8),
      last_reason: `☢ -2.5 NUCLEAR DISLIKE on ${chosen.title} — permanently blacklisted & magnet punched away.`,
      logs: [...prev.logs, `[DISLIKED -2.5 ☢] Blacklisted ${chosen.title}.`],
    }));
  };

  const simulateWildcard = () => {
    const cands = computeMockCandidates(state.magnet_2d, galaxy.tracks, true);
    const wild = cands.find((c) => c.chosen);
    if (!wild) return;
    setState((prev) => ({
      ...prev,
      candidates: cands,
      last_reason: `[WILD] 20% chaos roll picked ${wild.title} outside tightest cluster (cos ${wild.cosine.toFixed(2)}).`,
      logs: [...prev.logs, `[CHAOS] Wildcard triggered ──► ${wild.title}.`],
    }));
  };

  const advanceFlightStep = () => {
    setState((prev) => {
      if (!prev.flight_path.active || prev.flight_path.waypoints.length === 0) {
        const demo = buildDemoFlightPath(steps);
        const cands = computeMockCandidates(demo.waypoints[0], galaxy.tracks, false);
        return {
          ...prev,
          magnet_2d: demo.waypoints[0],
          flight_path: {
            active: true,
            raw_points: demo.raw,
            waypoints: demo.waypoints,
            steps,
            step_idx: 0,
          },
          candidates: cands,
          logs: [...prev.logs, "[PATH] Loaded demo 6-step flight path."],
        };
      }
      const nextIdx = prev.flight_path.step_idx + 1;
      if (nextIdx >= prev.flight_path.waypoints.length) {
        return {
          ...prev,
          flight_path: { active: false, raw_points: [], waypoints: [], steps, step_idx: 0 },
          last_reason: "Flight path complete — smoothly handed back to pure Rocchio drift.",
          logs: [...prev.logs, "[PATH] Destination reached. Returning to free drift."],
        };
      }
      const wp = prev.flight_path.waypoints[nextIdx];
      const roc = prev.rocchio_pull_2d ?? prev.magnet_2d;
      const blended = { x: wp.x * 0.7 + roc.x * 0.3, y: wp.y * 0.7 + roc.y * 0.3 };
      const cands = computeMockCandidates(blended, galaxy.tracks, false);
      const chosen = cands.find((c) => c.chosen);
      return {
        ...prev,
        magnet_2d: blended,
        now_playing: chosen
          ? {
              track_id: chosen.id,
              title: chosen.title,
              artist: chosen.artist,
              progress_ms: 0,
              duration_ms: 215_000,
              is_playing: true,
            }
          : prev.now_playing,
        flight_path: { ...prev.flight_path, step_idx: nextIdx },
        candidates: cands,
        last_reason: chosen
          ? `Leash step ${String(nextIdx + 1).padStart(2, "0")}/${String(prev.flight_path.steps).padStart(2, "0")} ──► ${chosen.title} (cos ${chosen.cosine.toFixed(2)}).`
          : prev.last_reason,
        logs: [...prev.logs, `[LEASH] Advanced to step ${nextIdx + 1}/${prev.flight_path.steps}.`],
      };
    });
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

      {/* Top-Left: Status & Engine Drawer */}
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
              style={{ ["--kc" as string]: "var(--spec-2)" }}
              onClick={() => onNavigate("/")}
            >
              LIVE
              <span className="cap">↗</span>
            </button>
          }
        />
        <EngineDrawer
          open={drawerOpen}
          engineState={state.engine_state}
          config={galaxy.config}
          logs={state.logs}
          onSaveConfig={() =>
            setState((p) => ({ ...p, logs: [...p.logs, "[PLAYGROUND] Config saved (mock)."] }))
          }
          onStart={() =>
            setState((p) => ({
              ...p,
              engine_state: "running",
              logs: [...p.logs, "[PLAYGROUND] Mock daemon started."],
            }))
          }
          onStop={() =>
            setState((p) => ({
              ...p,
              engine_state: "idle",
              logs: [...p.logs, "[PLAYGROUND] Mock daemon stopped."],
            }))
          }
          onClose={() => setDrawerOpen(false)}
        />
      </div>

      {/* Right Rail: Brain Telemetry */}
      <div style={{ position: "absolute", top: 16, right: 16, zIndex: 10 }}>
        <TelemetryRail
          candidates={state.candidates}
          recentEvents={state.recent_events}
          lastReason={state.last_reason}
        />
      </div>

      {/* Bottom-Left: Flight-Path Controls */}
      <div style={{ position: "absolute", bottom: 16, left: 16, zIndex: 10 }}>
        <FlightPathControls
          drawMode={drawMode}
          steps={steps}
          flightPath={state.flight_path}
          onToggleDraw={() => setDrawMode((v) => !v)}
          onStepsChange={handleStepsChange}
          onClearPath={handleClearPath}
        />
      </div>

      {/* Bottom-Right: Studio/0 Tactile Simulation Deck */}
      <div
        className="hw-glass"
        style={{
          position: "absolute",
          bottom: 16,
          right: 16,
          zIndex: 10,
          padding: "8px 10px",
          display: "flex",
          alignItems: "center",
          gap: 8,
          flexWrap: "wrap",
        }}
      >
        <span className="hw-chip" style={{ ["--chip-c" as string]: "var(--spec-8)" }}>
          SIM DECK
        </span>
        <button
          type="button"
          className="hw-key"
          style={{ ["--kc" as string]: "var(--spec-4)" }}
          onClick={simulateLike}
        >
          +2.5 LIKE
          <span className="cap">♥</span>
        </button>
        <button
          type="button"
          className="hw-key"
          style={{ ["--kc" as string]: "var(--spec-danger)" }}
          onClick={simulateNuclear}
        >
          −2.5 NUKE
          <span className="cap">☢</span>
        </button>
        <button
          type="button"
          className="hw-key"
          style={{ ["--kc" as string]: "var(--spec-7)" }}
          onClick={simulateWildcard}
        >
          WILD
          <span className="cap">★</span>
        </button>
        <button
          type="button"
          className="hw-key"
          style={{ ["--kc" as string]: "var(--spec-1)" }}
          onClick={advanceFlightStep}
        >
          STEP
          <span className="cap">▸</span>
        </button>
      </div>
    </div>
  );
};
