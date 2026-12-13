import CountUp from "../vendor/CountUp/CountUp";
import { useReducedMotion } from "../hooks/useReducedMotion";
import type { Candidate, QueueDecision } from "../types/galaxy";

function Row({ c, chosen, wild }: { c: Candidate; chosen: boolean; wild?: boolean }) {
  const reduced = useReducedMotion();
  return (
    <li className={`cand ${chosen ? "cand--chosen" : ""} ${wild ? "cand--wild" : ""}`}>
      <span className="cand__mark" aria-hidden>{chosen ? "▸" : ""}</span>
      <span className="cand__who">
        <span className="ellipsis cand__title">
          {wild && <span className="tag tag--wild">Wild</span>}
          {c.title}
        </span>
        <span className="ellipsis dim">{c.artist}</span>
      </span>
      <span className="cand__score num">
        {reduced ? c.score.toFixed(2) : <CountUp key={`${c.track_id}-${c.score}`} to={c.score} decimals={2} duration={0.6} trigger="load" />}
      </span>
      <span className="cand__bars" aria-label={`closeness ${c.cosine.toFixed(2)}, popularity rank ${c.yt_rank}, novelty ${c.novelty.toFixed(2)}`}>
        <i style={{ width: `${Math.round(c.cosine * 100)}%` }} />
        <i style={{ width: `${Math.max(4, 100 - c.yt_rank * 2)}%` }} />
        <i style={{ width: `${Math.round(c.novelty * 100)}%` }} />
      </span>
    </li>
  );
}

/** The 5 candidates the engine checked, the pick marked; a wildcard pick shows as an extra row. */
export function NextTrackPanel({ decision }: { decision: QueueDecision | null }) {
  return (
    <section className="panel next" aria-label="Next track candidates">
      <header className="panel__head">
        <span className="caps">Next pick</span>
        <span className="caps dim">score · close / pop / new</span>
      </header>
      {!decision ? (
        <div className="dim">The engine hasn't picked yet.</div>
      ) : (
        <ol className="cands">
          {decision.candidates.map((c) => (
            <Row key={c.track_id} c={c} chosen={!decision.chosen.wildcard && c.track_id === decision.chosen.track_id} />
          ))}
          {decision.chosen.wildcard && <Row c={decision.chosen} chosen wild />}
        </ol>
      )}
    </section>
  );
}
