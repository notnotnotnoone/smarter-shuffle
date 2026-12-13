import { useState } from "react";
import type { MockAction } from "../lib/mockEngine";
import type { MockSize } from "../hooks/usePlaygroundEngine";
import type { EngineStatus } from "../types/galaxy";

interface Props {
  run: (a: MockAction) => void;
  size: MockSize;
  onSize: (s: MockSize) => void;
  status: EngineStatus;
  autoplay: boolean;
  onAutoplay: (on: boolean) => void;
  routeMode: boolean;
  pending: number[];
  onRouteMode: (on: boolean) => void;
  onSetRoute: () => void;
  onClearRoute: () => void;
}

const ACTIONS: Array<[string, MockAction]> = [
  ["Decide", { t: "decide" }],
  ["Wildcard", { t: "decide", wildcard: true }],
  ["Play", { t: "play" }],
  ["Skip early", { t: "skip", early: true }],
  ["Skip late", { t: "skip", early: false }],
  ["Replay", { t: "replay" }],
  ["Like", { t: "like" }],
  ["Dislike", { t: "dislike" }],
  ["New planet", { t: "new_planet" }],
];

function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: T[]; onChange: (v: T) => void; label: string }) {
  return (
    <div className="seg" role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o} type="button" role="radio" aria-checked={value === o} className={`btn btn--ghost ${value === o ? "is-on" : ""}`} onClick={() => onChange(o)}>
          {o}
        </button>
      ))}
    </div>
  );
}

/** Collapsible mock-engine controls (hide it while recording). */
export function PlaygroundControls(p: Props) {
  const [open, setOpen] = useState(true);
  if (!open)
    return (
      <button type="button" className="panel btn btn--ghost controls-tab" onClick={() => setOpen(true)}>
        Controls
      </button>
    );
  return (
    <section className="panel controls" aria-label="Playground controls">
      <header className="panel__head">
        <span className="caps">Playground</span>
        <button type="button" className="btn btn--ghost" onClick={() => setOpen(false)} aria-label="Hide controls">
          Hide
        </button>
      </header>

      <div className="btn-row">
        <button type="button" className={`btn ${p.autoplay ? "is-on" : ""}`} aria-pressed={p.autoplay} onClick={() => p.onAutoplay(!p.autoplay)}>
          Demo autoplay
        </button>
      </div>

      <span className="caps">Engine actions</span>
      <div className="btn-row">
        {ACTIONS.map(([label, a]) => (
          <button key={label} type="button" className="btn btn--ghost" onClick={() => p.run(a)}>
            {label}
          </button>
        ))}
      </div>

      <span className="caps">Route {p.routeMode ? `· pick 2–6 systems (${p.pending.length})` : ""}</span>
      <div className="btn-row">
        {!p.routeMode ? (
          <button type="button" className="btn btn--ghost" onClick={() => p.onRouteMode(true)}>Choose systems</button>
        ) : (
          <>
            <button type="button" className="btn btn--go" disabled={p.pending.length < 2} onClick={p.onSetRoute}>Set route</button>
            <button type="button" className="btn btn--ghost" onClick={() => p.onRouteMode(false)}>Cancel</button>
          </>
        )}
        <button type="button" className="btn btn--ghost" onClick={p.onClearRoute}>Clear</button>
      </div>

      <span className="caps">Dataset</span>
      <Segmented label="Dataset" value={p.size} options={["normal", "large", "empty"]} onChange={p.onSize} />

      <span className="caps">Status</span>
      <Segmented label="Engine status" value={p.status} options={["running", "idle", "reconnecting"]} onChange={(s) => p.run({ t: "status", status: s })} />
    </section>
  );
}
