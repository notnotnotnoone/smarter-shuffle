import { describe, expect, it } from "vitest";
import { SceneBoundary } from "./SceneBoundary";

describe("SceneBoundary", () => {
  it("switches to the fallback when the 3D scene throws", () => {
    expect(SceneBoundary.getDerivedStateFromError(new Error("context lost"))).toEqual({ failed: true });
  });
});
