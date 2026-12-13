import { AnimatePresence, motion } from "motion/react";
import DecryptedText from "../vendor/DecryptedText/DecryptedText";
import { describeDecision, describeReward } from "../lib/describe";
import { useReducedMotion } from "../hooks/useReducedMotion";
import type { QueueDecision, RewardEvent } from "../types/galaxy";

type Row =
  | { key: string; ts: number; kind: "decision"; title: string; text: string; wild: boolean }
  | { key: string; ts: number; kind: "event"; title: string; text: string; tone: string };

const TONE: Record<RewardEvent["kind"], string> = {
  full: "pull", replay: "pull", like: "pull", skip_meh: "push", skip_ick: "push", nuclear: "reject",
};

const hhmm = (ts: number) => {
  const d = new Date(ts);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};

/** What you did, and what the engine took from it — newest first. */
export function DecisionLog({ decisions, events }: { decisions: QueueDecision[]; events: RewardEvent[] }) {
  const reduced = useReducedMotion();
  const rows: Row[] = [
    ...decisions.map((d): Row => ({
      key: d.id, ts: d.ts, kind: "decision", title: d.chosen.title, text: describeDecision(d), wild: d.chosen.wildcard,
    })),
    ...events.map((e): Row => ({ key: e.id, ts: e.ts, kind: "event", title: e.title, text: describeReward(e), tone: TONE[e.kind] })),
  ]
    .sort((a, b) => b.ts - a.ts)
    .slice(0, 14);
  const latestDecision = decisions[0]?.id;

  return (
    <section className="panel log" aria-label="Decision log">
      <header className="panel__head">
        <span className="caps">Decision log</span>
      </header>
      {rows.length === 0 && <div className="dim log__empty">Waiting for the first song…</div>}
      <ol className="log__rows" aria-live="polite">
        <AnimatePresence initial={false}>
          {rows.map((r) => (
            <motion.li
              key={r.key}
              layout={!reduced}
              initial={reduced ? false : { opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.25 }}
              className={`log__row ${r.kind === "decision" ? "log__row--decision" : `tone--${r.tone}`}`}
            >
              <span className="num dim">{hhmm(r.ts)}</span>
              {r.kind === "decision" ? (
                <span className="log__text ellipsis">
                  {r.wild && <span className="tag tag--wild">Wild</span>}
                  {r.key === latestDecision && !reduced ? (
                    <DecryptedText text={r.text} animateOn="view" sequential speed={18} maxIterations={8} encryptedClassName="dim" />
                  ) : (
                    r.text
                  )}
                </span>
              ) : (
                <span className="log__text ellipsis">
                  <span className="log__title">{r.title}</span> {r.text}
                </span>
              )}
            </motion.li>
          ))}
        </AnimatePresence>
      </ol>
    </section>
  );
}
