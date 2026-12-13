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
      className="hw-glass"
      style={{
        display: "flex",
        alignItems: "center",
        gap: 10,
        padding: "8px 10px",
        flexWrap: "wrap",
      }}
    >
      <button
        type="button"
        className={`hw-key ${drawMode ? "is-active" : ""}`}
        style={{ ["--kc" as string]: "var(--spec-8)" }}
        onClick={onToggleDraw}
      >
        {drawMode ? "DRAWING" : "DRAW PATH"}
        <span className="cap">✎</span>
      </button>

      {/* Recessed dark-ink step readout + tactile +/- */}
      <div
        className="hw-screen"
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 8,
          padding: "5px 10px",
          minHeight: 38,
        }}
      >
        <button
          type="button"
          style={{
            border: "none",
            background: "transparent",
            color: "var(--paper)",
            cursor: "pointer",
            fontWeight: 700,
            fontSize: 14,
            padding: "0 4px",
          }}
          onClick={() => onStepsChange(Math.max(2, steps - 1))}
        >
          −
        </button>
        <div style={{ textAlign: "center", lineHeight: 1 }}>
          <div className="doto-hero" style={{ fontSize: 17, color: "var(--spec-7)" }}>
            {flightPath.active
              ? `${String(Math.min(flightPath.step_idx + 1, flightPath.steps)).padStart(2, "0")}/${String(flightPath.steps).padStart(2, "0")}`
              : `${String(steps).padStart(2, "0")} ST`}
          </div>
          <div style={{ fontSize: 8, letterSpacing: "0.1em", opacity: 0.65, marginTop: 2 }}>
            {flightPath.active ? "LEASH 70/30" : "STEPS"}
          </div>
        </div>
        <button
          type="button"
          style={{
            border: "none",
            background: "transparent",
            color: "var(--paper)",
            cursor: "pointer",
            fontWeight: 700,
            fontSize: 14,
            padding: "0 4px",
          }}
          onClick={() => onStepsChange(Math.min(12, steps + 1))}
        >
          +
        </button>
      </div>

      {flightPath.active && (
        <button
          type="button"
          className="hw-key"
          style={{ ["--kc" as string]: "var(--ink-soft)" }}
          onClick={onClearPath}
        >
          CLEAR
          <span className="cap">×</span>
        </button>
      )}
    </div>
  );
};
