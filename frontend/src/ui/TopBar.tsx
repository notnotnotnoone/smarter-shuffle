import { useEffect, useState } from "react";
import { formatClock } from "../lib/describe";
import type { EngineStatus, NowPlaying } from "../types/galaxy";

interface Props {
  status: EngineStatus;
  nowPlaying: NowPlaying | null;
  follow: boolean;
  onToggleFollow: () => void;
  onOpenEngine: () => void;
}

const STATUS_LABEL: Record<EngineStatus, string> = { running: "Live", idle: "Idle", reconnecting: "Reconnecting" };

/** Engine status, now playing with progress, follow toggle and engine button. */
export function TopBar({ status, nowPlaying, follow, onToggleFollow, onOpenEngine }: Props) {
  // advance progress locally between ticks so the bar moves smoothly
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    setElapsed(0);
    if (!nowPlaying?.is_playing || status !== "running") return;
    const t0 = performance.now();
    const id = window.setInterval(() => setElapsed(performance.now() - t0), 500);
    return () => window.clearInterval(id);
  }, [nowPlaying, status]);

  const progress = nowPlaying ? Math.min(nowPlaying.duration_ms, nowPlaying.progress_ms + elapsed) : 0;
  const pct = nowPlaying && nowPlaying.duration_ms > 0 ? (progress / nowPlaying.duration_ms) * 100 : 0;

  return (
    <header className="panel topbar">
      <span className={`status status--${status}`}>
        <i aria-hidden /> {STATUS_LABEL[status]}
      </span>
      {nowPlaying ? (
        <div className="topbar__np">
          <span className="ellipsis topbar__title">{nowPlaying.title}</span>
          <span className="ellipsis topbar__artist">{nowPlaying.artist}</span>
          <span className="topbar__bar" aria-hidden>
            <span style={{ width: `${pct}%` }} />
          </span>
          <span className="num dim">{formatClock(progress)}</span>
        </div>
      ) : (
        <div className="topbar__np dim">Nothing playing</div>
      )}
      <button type="button" className={`btn btn--ghost ${follow ? "is-on" : ""}`} aria-pressed={follow} onClick={onToggleFollow}>
        Follow
      </button>
      <button type="button" className="btn btn--ghost" onClick={onOpenEngine}>
        Engine ⚙
      </button>
    </header>
  );
}
