import type { QueueDecision, RewardEvent } from "../types/galaxy";

export function formatClock(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

/** Plain-words line for what the user did and what the engine took from it (spec §4). */
export function describeReward(ev: RewardEvent): string {
  const at = ev.at_ms === undefined ? "" : ` at ${formatClock(ev.at_ms)}`;
  switch (ev.kind) {
    case "full":
      return "played full → more of this";
    case "skip_ick":
      return `skipped${at} → steer away`;
    case "skip_meh":
      return `skipped${at} → less of this sound`;
    case "replay":
      return "replayed → more of this, strongly";
    case "like":
      return "liked → pull toward this system";
    case "nuclear":
      return "added to Disliked → never again";
  }
}

export function describeDecision(d: QueueDecision): string {
  const n = d.candidates.length;
  return d.chosen.wildcard
    ? `${n} checked · wildcard pick ${d.chosen.title}`
    : `${n} checked · picked ${d.chosen.title} (${d.chosen.score.toFixed(2)})`;
}
