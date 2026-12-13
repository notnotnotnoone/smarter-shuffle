import React from "react";
import type { FlightPathState } from "../types/atlas";

interface FlightPathControlsProps {
  drawMode: boolean;
  steps: number;
  flightPath: FlightPathState;
  onToggleDraw: () => void;
  onStepsChange: (next: number) => void;
  onClearPath: () => void;
}

export const FlightPathControls: React.FC<FlightPathControlsProps> = ({
  drawMode,
  steps,
  flightPath,
  onToggleDraw,
  onStepsChange,
  onClearPath,
}) => {
  return (
    <div
      className="te-panel"
      style={{
        display: "flex",
        alignItems: "center",
        gap: 10,
        padding: "8px 12px",
        flexWrap: "wrap",
      }}
    >
      <button
        type="button"
        className={`te-btn ${drawMode ? "active" : ""}`}
        onClick={onToggleDraw}
      >
        {drawMode ? "✎ DRAWING PATH" : "✎ DRAW PATH"}
      </button>

      <div
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 6,
          border: "1px solid var(--border-hair)",
          padding: "3px 6px",
          background: "var(--bg-chalk)",
        }}
      >
        <span style={{ fontSize: 10, color: "var(--ink-secondary)" }}>STEPS</span>
        <button
          type="button"
          style={{ border: "none", background: "transparent", cursor: "pointer", fontWeight: 700 }}
          onClick={() => onStepsChange(Math.max(2, steps - 1))}
        >
          −
        </button>
        <span style={{ fontWeight: 700, minWidth: 18, textAlign: "center" }}>
          {String(steps).padStart(2, "0")}
        </span>
        <button
          type="button"
          style={{ border: "none", background: "transparent", cursor: "pointer", fontWeight: 700 }}
          onClick={() => onStepsChange(Math.min(12, steps + 1))}
        >
          +
        </button>
      </div>

      {flightPath.active && (
        <button type="button" className="te-btn" onClick={onClearPath}>
          CLEAR
        </button>
      )}

      <div
        style={{
          fontSize: 10,
          letterSpacing: "0.05em",
          color: flightPath.active ? "var(--signal-orange)" : "var(--ink-secondary)",
          fontWeight: 600,
        }}
      >
        {flightPath.active
          ? `[STEP ${String(Math.min(flightPath.step_idx + 1, flightPath.steps)).padStart(2, "0")}/${String(flightPath.steps).padStart(2, "0")} ──► LEASH 70/30]`
          : "[FREE DRIFT ──► ROCCHIO]"}
      </div>
    </div>
  );
};
