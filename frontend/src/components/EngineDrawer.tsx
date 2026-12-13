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
      className="te-panel"
      style={{
        width: 380,
        padding: 12,
        marginTop: 8,
        display: "flex",
        flexDirection: "column",
        gap: 10,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <span style={{ fontWeight: 700, letterSpacing: "0.06em" }}>
          ENGINE CONTROL // SPOTIFY DAEMON
        </span>
        <button
          type="button"
          onClick={onClose}
          style={{
            border: "none",
            background: "transparent",
            cursor: "pointer",
            color: "var(--ink-secondary)",
          }}
        >
          [×]
        </button>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <label style={{ fontSize: 10, color: "var(--ink-secondary)" }}>
          SEED PLAYLIST (URL OR ID)
          <input
            className="te-input"
            value={seed}
            onChange={(e) => setSeed(e.target.value)}
            placeholder="open.spotify.com/playlist/..."
          />
        </label>

        <label style={{ fontSize: 10, color: "var(--ink-secondary)" }}>
          DISLIKED SONGS PLAYLIST (NUCLEAR -2.5 + BLACKLIST)
          <input
            className="te-input"
            value={disliked}
            onChange={(e) => setDisliked(e.target.value)}
            placeholder="Optional playlist URL or ID"
          />
        </label>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
          <label style={{ fontSize: 10, color: "var(--ink-secondary)" }}>
            CLIENT ID
            <input
              className="te-input"
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              placeholder="Spotify Client ID"
            />
          </label>
          <label style={{ fontSize: 10, color: "var(--ink-secondary)" }}>
            CLIENT SECRET {config.has_client_secret ? "(SAVED)" : ""}
            <input
              className="te-input"
              type="password"
              value={clientSecret}
              onChange={(e) => setClientSecret(e.target.value)}
              placeholder={config.has_client_secret ? "••••••••" : "Spotify Secret"}
            />
          </label>
        </div>

        <label style={{ fontSize: 10, color: "var(--ink-secondary)" }}>
          REDIRECT URI
          <input
            className="te-input"
            value={redirectUri}
            onChange={(e) => setRedirectUri(e.target.value)}
          />
        </label>
      </div>

      <div style={{ display: "flex", gap: 8 }}>
        <button type="button" className="te-btn" onClick={handleSave}>
          SAVE CFG
        </button>
        <button
          type="button"
          className="te-btn primary"
          disabled={isRunning}
          onClick={() => {
            handleSave();
            onStart();
          }}
        >
          ▶ START
        </button>
        <button
          type="button"
          className="te-btn danger"
          disabled={!isRunning}
          onClick={onStop}
        >
          ■ STOP
        </button>
      </div>

      <div
        style={{
          background: "var(--bg-chalk)",
          border: "1px solid var(--border-hair)",
          padding: 8,
          height: 104,
          overflowY: "auto",
          fontSize: 10,
          lineHeight: 1.5,
          color: "var(--ink-secondary)",
        }}
      >
        {logs.length === 0 ? (
          <div>[READY] Paste playlists and press START.</div>
        ) : (
          logs.slice(-12).map((line, idx) => <div key={idx}>{line}</div>)
        )}
      </div>
    </div>
  );
};
