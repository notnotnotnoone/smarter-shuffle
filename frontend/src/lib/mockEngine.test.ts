import { describe, expect, it } from "vitest";
import { createMockEngine, DEMO_SCRIPT } from "./mockEngine";
import { generateMockGalaxy } from "./mockGalaxy";
import { initialView, reduce, type EngineView } from "./engineView";
import type { WsEnvelope } from "../types/galaxy";

const galaxy = generateMockGalaxy({ seed: 3, size: "normal" });
const apply = (v: EngineView, msgs: WsEnvelope[]) => msgs.reduce((acc, m) => reduce(acc, m, 0), v);

describe("mock engine", () => {
  it("decide emits a queue_decision with 5 candidates", () => {
    const eng = createMockEngine(galaxy, 1);
    let v = apply(initialView(galaxy), eng.run({ t: "play" }, initialView(galaxy)));
    const out = eng.run({ t: "decide" }, v);
    const d = out.find((m) => m.type === "queue_decision");
    expect(d?.type).toBe("queue_decision");
    if (d?.type === "queue_decision") {
      expect(d.payload.candidates).toHaveLength(5);
      expect(d.payload.chosen.wildcard).toBe(false);
    }
    v = apply(v, out);
    expect(v.snapshot.last_decision).not.toBeNull();
  });

  it("wildcard chosen is not among candidates", () => {
    const eng = createMockEngine(galaxy, 2);
    const v = apply(initialView(galaxy), eng.run({ t: "play" }, initialView(galaxy)));
    const d = eng.run({ t: "decide", wildcard: true }, v).find((m) => m.type === "queue_decision");
    if (d?.type !== "queue_decision") throw new Error("no decision");
    expect(d.payload.chosen.wildcard).toBe(true);
    expect(d.payload.candidates.map((c) => c.track_id)).not.toContain(d.payload.chosen.track_id);
  });

  it("dislike emits nuclear for now playing", () => {
    const eng = createMockEngine(galaxy, 4);
    const v = apply(initialView(galaxy), eng.run({ t: "play" }, initialView(galaxy)));
    const r = eng.run({ t: "dislike" }, v).find((m) => m.type === "reward_event");
    if (r?.type !== "reward_event") throw new Error("no reward");
    expect(r.payload.kind).toBe("nuclear");
    expect(r.payload.track_id).toBe(v.snapshot.now_playing?.track_id);
  });

  it("DEMO_SCRIPT spans 55–65 s and covers every engine moment", () => {
    const last = DEMO_SCRIPT[DEMO_SCRIPT.length - 1].atMs;
    expect(last).toBeGreaterThanOrEqual(55000);
    expect(last).toBeLessThanOrEqual(65000);
    const kinds = DEMO_SCRIPT.map((s) => s.action);
    expect(kinds.some((a) => a.t === "decide" && !a.wildcard)).toBe(true);
    expect(kinds.some((a) => a.t === "decide" && a.wildcard)).toBe(true);
    for (const t of ["skip", "like", "dislike", "hop"]) expect(kinds.some((a) => a.t === t)).toBe(true);
  });

  it("running the whole script never throws and visits at least 2 systems", () => {
    const eng = createMockEngine(galaxy, 5);
    let v = initialView(galaxy);
    for (const step of DEMO_SCRIPT) v = apply(v, eng.run(step.action, v));
    const systems = new Set(
      v.history.map((id) => v.galaxy.tracks.find((t) => t.id === id)?.system_id),
    );
    expect(systems.size).toBeGreaterThanOrEqual(2);
    expect(v.snapshot.blacklist.length).toBeGreaterThanOrEqual(1);
  });
});
