import { describe, expect, it } from "vitest";
import { describeDecision, describeReward, formatClock } from "./describe";
import type { QueueDecision, RewardEvent, RewardKind } from "../types/galaxy";

const ev = (kind: RewardKind, at_ms?: number): RewardEvent => ({
  id: "e", ts: 0, track_id: "t", title: "Holocene", artist: "Bon Iver", kind, reward: 0, at_ms,
});

const cand = (id: string, title: string, score: number) => ({
  track_id: id, title, artist: "x", score, cosine: 0.9, yt_rank: 1, novelty: 0.2,
});

const decision = (wildcard: boolean): QueueDecision => ({
  id: "d", ts: 0,
  candidates: [1, 2, 3, 4, 5].map((i) => cand(`c${i}`, `C${i}`, 0.5)),
  chosen: { ...cand("k", "Kid A", 0.9134), wildcard },
  reason_text: "",
});

describe("describe", () => {
  it("formats clock as m:ss", () => {
    expect(formatClock(8000)).toBe("0:08");
    expect(formatClock(134000)).toBe("2:14");
  });
  it("full", () => expect(describeReward(ev("full"))).toBe("played full → more of this"));
  it("skip_ick", () => expect(describeReward(ev("skip_ick", 8000))).toBe("skipped at 0:08 → steer away"));
  it("skip_meh", () => expect(describeReward(ev("skip_meh", 42000))).toBe("skipped at 0:42 → less of this sound"));
  it("skip without at_ms", () => expect(describeReward(ev("skip_ick"))).toBe("skipped → steer away"));
  it("replay", () => expect(describeReward(ev("replay"))).toBe("replayed → more of this, strongly"));
  it("like", () => expect(describeReward(ev("like"))).toBe("liked → pull toward this system"));
  it("nuclear", () => expect(describeReward(ev("nuclear"))).toBe("added to Disliked → never again"));
  it("decision", () => expect(describeDecision(decision(false))).toBe("5 checked · picked Kid A (0.91)"));
  it("wildcard decision", () => expect(describeDecision(decision(true))).toBe("5 checked · wildcard pick Kid A"));
});
