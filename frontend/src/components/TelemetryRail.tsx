import React, { useState } from "react";
import { formatAsciiBar } from "../lib/geometry";
import type { CandidateReceipt, RewardEvent } from "../types/atlas";

interface TelemetryRailProps {
  candidates: CandidateReceipt[];
  recentEvents: RewardEvent[];
  lastReason: string;
}

function eventBadge(ev: RewardEvent): { label: string; color: string } {
  switch (ev.kind) {
    case "like":
      return { label: "+2.5 LIKE", color: "var(--signal-teal)" };
    case "replay":
      return { label: "+2.5 REPLAY", color: "var(--signal-teal)" };
    case "full":
      return { label: "+1.0 FULL", color: "var(--ink-primary)" };
    case "skip_meh":
      return { label: "-0.3 SKIP", color: "var(--ink-secondary)" };
    case "skip_ick":
      return { label: "-1.0 ICK", color: "var(--signal-orange)" };
    case "nuclear":
      return { label: "-2.5 NUCLEAR ☢", color: "var(--signal-vermilion)" };
  }
}

export const TelemetryRail: React.FC<TelemetryRailProps> = ({
  candidates,
  recentEvents,
  lastReason,
}) => {
  const [collapsed, setCollapsed] = useState(false);

  if (collapsed) {
    return (
      <button type="button" className="te-btn" onClick={() => setCollapsed(false)}>
        TELEMETRY ◂
      </button>
    );
  }

  return (
    <div
      className="te-panel"
      style={{
        width: 300,
        maxHeight: "calc(100vh - 32px)",
        overflowY: "auto",
        padding: 12,
        display: "flex",
        flexDirection: "column",
        gap: 12,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={{ fontWeight: 700, letterSpacing: "0.06em" }}>
          BRAIN TELEMETRY // NEXT
        </span>
        <button
          type="button"
          onClick={() => setCollapsed(true)}
          style={{
            border: "none",
            background: "transparent",
            cursor: "pointer",
            color: "var(--ink-secondary)",
          }}
        >
          [─]
        </button>
      </div>

      {/* Candidate Radar */}
      <div>
        <div style={{ fontSize: 10, color: "var(--ink-secondary)", marginBottom: 6 }}>
          NEXT-TRACK RADAR (TOP 5)
        </div>
        {candidates.length === 0 ? (
          <div style={{ fontSize: 11, color: "var(--ink-muted)" }}>
            Awaiting next queue computation...
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {candidates.slice(0, 5).map((c) => (
              <div
                key={c.id}
                style={{
                  padding: "6px 8px",
                  background: c.chosen ? "var(--bg-panel-muted)" : "var(--bg-chalk)",
                  border: `1px solid ${c.chosen ? "var(--signal-orange)" : "var(--border-hair)"}`,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 6,
                  }}
                >
                  <span
                    style={{
                      fontWeight: c.chosen ? 700 : 500,
                      fontSize: 11,
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {c.chosen ? "──► " : "+ "}
                    {c.title}
                  </span>
                  {c.wildcard && (
                    <span
                      className="te-tag"
                      style={{
                        borderColor: "var(--signal-orange)",
                        color: "var(--signal-orange)",
                        fontWeight: 700,
                      }}
                    >
                      WILD
                    </span>
                  )}
                </div>
                <div style={{ fontSize: 10, color: "var(--ink-secondary)", marginTop: 1 }}>
                  {c.artist} · SCORE {c.score.toFixed(2)}
                </div>
                <div style={{ fontSize: 9, color: "var(--ink-secondary)", marginTop: 4 }}>
                  COS {formatAsciiBar(c.cosine, 5)} {c.cosine.toFixed(2)} | YT{" "}
                  {c.yt_rank.toFixed(2)} | NOV {c.novelty.toFixed(2)}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Zero-LLM Receipt */}
      {lastReason && (
        <div
          style={{
            padding: "6px 8px",
            background: "var(--bg-chalk)",
            borderLeft: "2px solid var(--signal-orange)",
            fontSize: 10,
            lineHeight: 1.45,
            color: "var(--ink-secondary)",
          }}
        >
          <div style={{ fontWeight: 700, color: "var(--ink-primary)", marginBottom: 2 }}>
            RECEIPT
          </div>
          {lastReason}
        </div>
      )}

      {/* Recent Signal Feed */}
      <div>
        <div style={{ fontSize: 10, color: "var(--ink-secondary)", marginBottom: 6 }}>
          RECENT SIGNALS
        </div>
        {recentEvents.length === 0 ? (
          <div style={{ fontSize: 11, color: "var(--ink-muted)" }}>No signals graded yet.</div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            {recentEvents.slice(0, 5).map((ev) => {
              const badge = eventBadge(ev);
              return (
                <div
                  key={ev.id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    gap: 8,
                    fontSize: 10,
                    padding: "4px 6px",
                    borderBottom: "1px solid var(--border-hair)",
                  }}
                >
                  <span
                    style={{
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {ev.title}
                  </span>
                  <span style={{ color: badge.color, fontWeight: 700, whiteSpace: "nowrap" }}>
                    {badge.label}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
