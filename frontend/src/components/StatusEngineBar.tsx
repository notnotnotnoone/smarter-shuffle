import React from "react";
import type { AtlasState, NowPlayingState } from "../types/atlas";

interface StatusEngineBarProps {
  engineState: AtlasState["engine_state"];
  nowPlaying: NowPlayingState | null;
  drawerOpen: boolean;
  onToggleDrawer: () => void;
  rightSlot?: React.ReactNode;
}

function fmtTime(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000));
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export const StatusEngineBar: React.FC<StatusEngineBarProps> = ({
  engineState,
  nowPlaying,
  drawerOpen,
  onToggleDrawer,
  rightSlot,
}) => {
  const ratio =
    nowPlaying && nowPlaying.duration_ms > 0
      ? Math.max(0, Math.min(1, nowPlaying.progress_ms / nowPlaying.duration_ms))
      : 0;

  const statusColor =
    engineState === "running"
      ? "var(--spec-5)"
      : engineState === "reconnecting"
        ? "var(--spec-8)"
        : "var(--ink-soft)";

  const statusLabel =
    engineState === "running"
      ? "LIVE"
      : engineState === "reconnecting"
        ? "SYNC"
        : "IDLE";

  return (
    <div
      className="hw-glass"
      style={{
        display: "flex",
        alignItems: "center",
        gap: 12,
        padding: "8px 10px 8px 14px",
        maxWidth: 560,
      }}
    >
      <div
        className="hw-chip"
        style={{
          ["--chip-c" as string]: statusColor,
          padding: "5px 9px",
        }}
      >
        <span
          style={{
            width: 7,
            height: 7,
            borderRadius: "50%",
            background: statusColor,
            boxShadow: engineState === "running" ? `0 0 8px ${statusColor}` : "none",
          }}
        />
        {statusLabel}
      </div>

      <div style={{ minWidth: 160, flex: 1 }}>
        {nowPlaying ? (
          <>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "baseline",
                gap: 10,
              }}
            >
              <div
                style={{
                  fontWeight: 700,
                  fontSize: 12,
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                }}
              >
                {nowPlaying.title}{" "}
                <span style={{ fontWeight: 400, color: "var(--ink-soft)" }}>
                  — {nowPlaying.artist}
                </span>
              </div>
              <span
                className="doto-hero"
                style={{ fontSize: 13, color: "var(--ink)", whiteSpace: "nowrap" }}
              >
                {fmtTime(nowPlaying.progress_ms)}
              </span>
            </div>
            {/* Sleek luminous candy progress bar */}
            <div
              style={{
                marginTop: 5,
                height: 5,
                borderRadius: 99,
                background: "var(--grid-line)",
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  width: `${ratio * 100}%`,
                  height: "100%",
                  borderRadius: 99,
                  background: "var(--spec-1)",
                  transition: "width 350ms linear",
                }}
              />
            </div>
          </>
        ) : (
          <div style={{ fontSize: 11, color: "var(--ink-soft)" }}>
            STANDBY · OPEN ENGINE TO CONNECT
          </div>
        )}
      </div>

      {rightSlot}

      <button
        type="button"
        className={`hw-key ${drawerOpen ? "is-active" : ""}`}
        style={{ ["--kc" as string]: drawerOpen ? "var(--spec-8)" : "var(--ink)" }}
        onClick={onToggleDrawer}
      >
        ENGINE
        <span className="cap">{drawerOpen ? "▴" : "▾"}</span>
      </button>
    </div>
  );
};
