import { useEffect, useState } from "react";
import type { EngineConfigSummary, EngineStatus } from "../types/galaxy";

export interface EngineConfigInput {
  seed_playlist: string;
  disliked_playlist: string;
  client_id: string;
  client_secret: string;
  redirect_uri: string;
}

interface EngineDrawerProps {
  open: boolean;
  engineState: EngineStatus;
  config: EngineConfigSummary;
  logs: string[];
  onSaveConfig: (cfg: EngineConfigInput) => void;
  onStart: () => void;
  onStop: () => void;
  onRebuild: () => void;
  onClose: () => void;
}

/** Engine settings and controls (replaces the Tkinter launcher). */
export function EngineDrawer({ open, engineState, config, logs, onSaveConfig, onStart, onStop, onRebuild, onClose }: EngineDrawerProps) {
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

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  const isRunning = engineState === "running";
  const save = () =>
    onSaveConfig({
      seed_playlist: seed.trim(),
      disliked_playlist: disliked.trim(),
      client_id: clientId.trim(),
      client_secret: clientSecret.trim(),
      redirect_uri: redirectUri.trim(),
    });

  return (
    <aside className="panel drawer" aria-label="Engine settings">
      <header className="panel__head">
        <span className="caps">Engine</span>
        <button type="button" className="btn btn--ghost" onClick={onClose} aria-label="Close engine settings">
          Esc ×
        </button>
      </header>

      <label className="field">
        <span className="caps">Seed playlist</span>
        <input value={seed} onChange={(e) => setSeed(e.target.value)} placeholder="open.spotify.com/playlist/…" />
      </label>
      <label className="field">
        <span className="caps">Disliked songs playlist</span>
        <input value={disliked} onChange={(e) => setDisliked(e.target.value)} placeholder="Optional playlist URL or ID" />
      </label>
      <div className="field-row">
        <label className="field">
          <span className="caps">Client ID</span>
          <input value={clientId} onChange={(e) => setClientId(e.target.value)} />
        </label>
        <label className="field">
          <span className="caps">Client secret {config.has_client_secret ? "· saved" : ""}</span>
          <input
            type="password"
            value={clientSecret}
            onChange={(e) => setClientSecret(e.target.value)}
            placeholder={config.has_client_secret ? "••••••••" : ""}
          />
        </label>
      </div>
      <label className="field">
        <span className="caps">Redirect URI</span>
        <input value={redirectUri} onChange={(e) => setRedirectUri(e.target.value)} />
      </label>

      <div className="btn-row">
        <button type="button" className="btn" onClick={save}>Save</button>
        <button type="button" className="btn btn--go" disabled={isRunning} onClick={() => { save(); onStart(); }}>Start</button>
        <button type="button" className="btn btn--stop" disabled={!isRunning} onClick={onStop}>Stop</button>
        <button type="button" className="btn btn--ghost" onClick={onRebuild}>Rebuild galaxy</button>
      </div>

      <div className="drawer__log" role="log">
        {logs.length === 0 ? <div className="dim">Paste your playlists and press Start.</div> : logs.slice(-12).map((l, i) => <div key={i}>{l}</div>)}
      </div>
    </aside>
  );
}
