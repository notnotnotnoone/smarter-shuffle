import React from "react";
import { formatAsciiBar } from "../lib/geometry";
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
      ? nowPlaying.progress_ms / nowPlaying.duration_ms
      : 0;

  const badgeColor =
    engineState === "running"
      ? "var(--signal-orange)"
      : engineState === "reconnecting"
        ? "var(--signal-vermilion)"
        : "var(--ink-secondary)";

  const badgeText =
    engineState === "running"
      ? "● LIVE"
      : engineState === "reconnecting"
        ? "○ RECONNECTING"
        : "○ IDLE";

  return (
    <div
      className="te-panel"
      style={{
        display: "flex",
        alignItems: "center",
        gap: 12,
        padding: "8px 12px",
        maxWidth: 580,
      }}
    >
      <span
        style={{
          fontWeight: 700,
          fontSize: 11,
          letterSpacing: "0.06em",
          color: badgeColor,
          whiteSpace: "nowrap",
        }}
      >
        [{badgeText}]
      </span>

      <div style={{ minWidth: 0, flex: 1 }}>
        {nowPlaying ? (
          <>
            <div
              style={{
                fontWeight: 700,
                fontSize: 11,
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
              }}
            >
              {nowPlaying.title}{" "}
              <span style={{ fontWeight: 400, color: "var(--ink-secondary)" }}>
                — {nowPlaying.artist}
              </span>
            </div>
            <div style={{ fontSize: 10, color: "var(--ink-secondary)", marginTop: 2 }}>
              [{formatAsciiBar(ratio, 12)}] {fmtTime(nowPlaying.progress_ms)} /{" "}
              {fmtTime(nowPlaying.duration_ms)}
            </div>
          </>
        ) : (
          <div style={{ fontSize: 11, color: "var(--ink-secondary)" }}>
            NO ACTIVE PLAYBACK · OPEN ENGINE TO START
          </div>
        )}
      </div>

      {rightSlot}

      <button
        type="button"
        className={`te-btn ${drawerOpen ? "active" : ""}`}
        onClick={onToggleDrawer}
      >
        ENGINE {drawerOpen ? "▴" : "▾"}
      </button>
    </div>
  );
};
