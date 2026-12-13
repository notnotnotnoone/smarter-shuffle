import React, { useEffect, useState } from "react";
import type { AtlasState, EngineConfigSummary } from "../types/atlas";

export interface EngineConfigInput {
  seed_playlist: string;
  disliked_playlist: string;
  client_id: string;
  client_secret: string;
  redirect_uri: string;
}

interface EngineDrawerProps {
  open: boolean;
  engineState: AtlasState["engine_state"];
  config: EngineConfigSummary;
  logs: string[];
  onSaveConfig: (cfg: EngineConfigInput) => void;
  onStart: () => void;
  onStop: () => void;
  onClose: () => void;
}

export const EngineDrawer: React.FC<EngineDrawerProps> = ({
  open,
  engineState,
  config,
  logs,
  onSaveConfig,
  onStart,
  onStop,
  onClose,
}) => {
  const [seed, setSeed] = useState(config.seed_playlist);
  const [disliked, setDisliked] = useState(config.disliked_playlist);
  const [clientId, setClientId] = useState(config.client_id);
  const [clientSecret, setClientSecret] = useState("");
  const [redirectUri, setRedirectUri] = useState(config.redirect_uri);

  useEffect(() => {
    setSeed(config.seed_playlist);
    setDisliked(config.disliked_playlist);
    setClientId(config.client_id);
    setRedirectUri(config.redirect_uri);
  }, [config]);

  if (!open) return null;

  const isRunning = engineState === "running";

  const handleSave = () => {
    onSaveConfig({
      seed_playlist: seed.trim(),
      disliked_playlist: disliked.trim(),
      client_id: clientId.trim(),
      client_secret: clientSecret.trim(),
      redirect_uri: redirectUri.trim(),
    });
  };

  return (
    <div
      className="hw-card"
      style={{
        width: 396,
        padding: 16,
        marginTop: 10,
        display: "flex",
        flexDirection: "column",
        gap: 12,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span className="doto-hero" style={{ fontSize: 16 }}>
          DAEMON ENGINE
        </span>
        <button
          type="button"
          className="hw-chip"
          style={{ border: "none", cursor: "pointer", ["--chip-c" as string]: "var(--ink-soft)" }}
          onClick={onClose}
        >
          ESC ×
        </button>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <label style={{ fontSize: 10, fontWeight: 700, color: "var(--ink-soft)" }}>
          SEED PLAYLIST
          <input
            className="hw-input"
            style={{ marginTop: 4 }}
            value={seed}
            onChange={(e) => setSeed(e.target.value)}
            placeholder="open.spotify.com/playlist/..."
          />
        </label>

        <label style={{ fontSize: 10, fontWeight: 700, color: "var(--ink-soft)" }}>
          DISLIKED PLAYLIST (−2.5 NUCLEAR + BLACKLIST)
          <input
            className="hw-input"
            style={{ marginTop: 4 }}
            value={disliked}
            onChange={(e) => setDisliked(e.target.value)}
            placeholder="Optional playlist URL or ID"
          />
        </label>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
          <label style={{ fontSize: 10, fontWeight: 700, color: "var(--ink-soft)" }}>
            CLIENT ID
            <input
              className="hw-input"
              style={{ marginTop: 4 }}
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
            />
          </label>
          <label style={{ fontSize: 10, fontWeight: 700, color: "var(--ink-soft)" }}>
            CLIENT SECRET {config.has_client_secret ? "· SAVED" : ""}
            <input
              className="hw-input"
              style={{ marginTop: 4 }}
              type="password"
              value={clientSecret}
              onChange={(e) => setClientSecret(e.target.value)}
              placeholder={config.has_client_secret ? "••••••••" : ""}
            />
          </label>
        </div>
      </div>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button
          type="button"
          className="hw-key"
          style={{ ["--kc" as string]: "var(--spec-2)" }}
          onClick={handleSave}
        >
          SAVE
          <span className="cap">✓</span>
        </button>
        <button
          type="button"
          className="hw-key"
          style={{ ["--kc" as string]: "var(--spec-5)" }}
          disabled={isRunning}
          onClick={() => {
            handleSave();
            onStart();
          }}
        >
          START
          <span className="cap">▶</span>
        </button>
        <button
          type="button"
          className="hw-key"
          style={{ ["--kc" as string]: "var(--spec-danger)" }}
          disabled={!isRunning}
          onClick={onStop}
        >
          STOP
          <span className="cap">■</span>
        </button>
      </div>

      {/* Recessed deep-ink log screen */}
      <div
        className="hw-screen"
        style={{
          padding: "10px 12px",
          height: 98,
          overflowY: "auto",
          fontSize: 10,
          lineHeight: 1.55,
          color: "color-mix(in srgb, var(--paper) 82%, var(--spec-3))",
        }}
      >
        {logs.length === 0 ? (
          <div>[READY] Paste playlists and press START.</div>
        ) : (
          logs.slice(-10).map((line, idx) => <div key={idx}>{line}</div>)
        )}
      </div>
    </div>
  );
};
