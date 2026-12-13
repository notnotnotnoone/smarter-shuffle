import React, { useState } from "react";
import type { CandidateReceipt, RewardEvent } from "../types/atlas";

interface TelemetryRailProps {
  candidates: CandidateReceipt[];
  recentEvents: RewardEvent[];
  lastReason: string;
}

function eventBadge(ev: RewardEvent): { label: string; color: string } {
  switch (ev.kind) {
    case "like":
      return { label: "+2.5 LIKE", color: "var(--spec-4)" };
    case "replay":
      return { label: "+2.5 REPLAY", color: "var(--spec-4)" };
    case "full":
      return { label: "+1.0 FULL", color: "var(--spec-1)" };
    case "skip_meh":
      return { label: "-0.3 SKIP", color: "var(--ink-soft)" };
    case "skip_ick":
      return { label: "-1.0 ICK", color: "var(--spec-8)" };
    case "nuclear":
      return { label: "-2.5 NUKE", color: "var(--spec-danger)" };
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
      <button
        type="button"
        className="hw-key"
        style={{ ["--kc" as string]: "var(--spec-1)" }}
        onClick={() => setCollapsed(false)}
      >
        RADAR
        <span className="cap">◂</span>
      </button>
    );
  }

  const chosen = candidates.find((c) => c.chosen) ?? candidates[0] ?? null;

  return (
    <div
      className="hw-card"
      style={{
        width: 316,
        maxHeight: "calc(100vh - 92px)",
        overflowY: "auto",
        padding: 14,
        display: "flex",
        flexDirection: "column",
        gap: 12,
      }}
    >
      {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: "50%",
              background: "var(--spec-1)",
              boxShadow: "0 0 8px var(--spec-2)",
            }}
          />
          <span style={{ fontWeight: 700, fontSize: 11, letterSpacing: "0.08em" }}>
            COMPUTE RADAR
          </span>
        </div>
        <button
          type="button"
          className="hw-chip"
          style={{ border: "none", cursor: "pointer", ["--chip-c" as string]: "var(--ink-soft)" }}
          onClick={() => setCollapsed(true)}
        >
          HIDE
        </button>
      </div>

      {/* Recessed Deep-Ink Hero Telemetry Screen */}
      <div className="hw-screen" style={{ padding: "12px 14px" }}>
        {chosen ? (
          <>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span
                style={{
                  fontSize: 9,
                  letterSpacing: "0.12em",
                  color: chosen.wildcard ? "var(--spec-8)" : "var(--spec-3)",
                  fontWeight: 700,
                }}
              >
                {chosen.wildcard ? "● CHAOS WILDCARD LOCK" : "● NEXT QUEUE TARGET"}
              </span>
              <span style={{ fontSize: 9, opacity: 0.65 }}>COSINE</span>
            </div>

            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "baseline",
                marginTop: 6,
                gap: 10,
              }}
            >
              <div style={{ minWidth: 0 }}>
                <div
                  style={{
                    fontWeight: 700,
                    fontSize: 13,
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {chosen.title}
                </div>
                <div style={{ fontSize: 10, opacity: 0.7 }}>{chosen.artist}</div>
              </div>
              <div
                className="doto-hero"
                style={{
                  fontSize: 30,
                  lineHeight: 1,
                  color: chosen.wildcard ? "var(--spec-8)" : "var(--spec-3)",
                }}
              >
                {chosen.cosine.toFixed(2)}
              </div>
            </div>

            {/* Segmented LED score meters */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8, marginTop: 10 }}>
              {[
                { label: "COS", val: chosen.cosine, color: "var(--spec-3)" },
                { label: "YT", val: chosen.yt_rank, color: "var(--spec-5)" },
                { label: "NOV", val: chosen.novelty, color: "var(--spec-7)" },
              ].map((m) => (
                <div key={m.label}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontSize: 9,
                      opacity: 0.75,
                      marginBottom: 3,
                    }}
                  >
                    <span>{m.label}</span>
                    <span>{m.val.toFixed(2)}</span>
                  </div>
                  <div
                    style={{
                      height: 4,
                      borderRadius: 99,
                      background: "rgba(255,255,255,0.14)",
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        width: `${Math.round(m.val * 100)}%`,
                        height: "100%",
                        background: m.color,
                        borderRadius: 99,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </>
        ) : (
          <div style={{ fontSize: 11, opacity: 0.7 }}>Awaiting next queue computation...</div>
        )}
      </div>

      {/* Candidate Queue Stack */}
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <div style={{ fontSize: 10, fontWeight: 700, color: "var(--ink-soft)", letterSpacing: "0.08em" }}>
          CANDIDATE POOL (TOP 5)
        </div>
        {candidates.slice(0, 5).map((c) => (
          <div
            key={c.id}
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 8,
              padding: "7px 10px",
              borderRadius: 10,
              background: c.chosen
                ? "color-mix(in srgb, var(--spec-1) 10%, var(--paper))"
                : "var(--paper)",
              border: `1px solid ${c.chosen ? "color-mix(in srgb, var(--spec-1) 45%, var(--plastic-edge))" : "var(--grid-line)"}`,
            }}
          >
            <div style={{ minWidth: 0 }}>
              <div
                style={{
                  fontWeight: 700,
                  fontSize: 11,
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                }}
              >
                {c.title}
              </div>
              <div style={{ fontSize: 10, color: "var(--ink-soft)" }}>{c.artist}</div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 6, flex: "none" }}>
              {c.wildcard && (
                <span className="hw-chip" style={{ ["--chip-c" as string]: "var(--spec-8)" }}>
                  WILD
                </span>
              )}
              <span className="doto-hero" style={{ fontSize: 15 }}>
                {c.score.toFixed(2)}
              </span>
            </div>
          </div>
        ))}
      </div>

      {/* Compact Receipt */}
      {lastReason && (
        <div
          style={{
            padding: "8px 10px",
            borderRadius: 10,
            background: "var(--paper)",
            border: "1px solid var(--grid-line)",
            fontSize: 10,
            lineHeight: 1.45,
            color: "var(--ink-soft)",
          }}
        >
          {lastReason}
        </div>
      )}

      {/* Recent Signal Feed */}
      <div>
        <div
          style={{
            fontSize: 10,
            fontWeight: 700,
            color: "var(--ink-soft)",
            letterSpacing: "0.08em",
            marginBottom: 6,
          }}
        >
          RECENT SIGNALS
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          {recentEvents.slice(0, 4).map((ev) => {
            const badge = eventBadge(ev);
            return (
              <div
                key={ev.id}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 8,
                  fontSize: 11,
                }}
              >
                <span
                  style={{
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    color: "var(--ink)",
                  }}
                >
                  {ev.title}
                </span>
                <span className="hw-chip" style={{ ["--chip-c" as string]: badge.color }}>
                  {badge.label}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
