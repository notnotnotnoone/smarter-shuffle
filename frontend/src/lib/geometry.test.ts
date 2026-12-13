import { describe, expect, it } from "vitest";
import {
  findNearestSphere,
  formatAsciiBar,
  resamplePolyline,
  screenToWorld,
  worldToScreen,
} from "./geometry";

describe("geometry utilities", () => {
  it("round-trips world and screen coordinates with zoom and pan", () => {
    const vp = { width: 1000, height: 800, panX: 40, panY: -20, zoom: 1.5 };
    const world = { x: 0.35, y: -0.6 };
    const screen = worldToScreen(world, vp);
    const back = screenToWorld(screen, vp);
    expect(back.x).toBeCloseTo(world.x, 5);
    expect(back.y).toBeCloseTo(world.y, 5);
  });

  it("resamples a polyline into N evenly spaced waypoints preserving endpoints", () => {
    const pts = resamplePolyline(
      [
        { x: 0, y: 0 },
        { x: 1, y: 0 },
        { x: 1, y: 1 },
      ],
      5,
    );
    expect(pts).toHaveLength(5);
    expect(pts[0]).toEqual({ x: 0, y: 0 });
    expect(pts[4]).toEqual({ x: 1, y: 1 });
    expect(pts[2].x).toBeCloseTo(1, 3);
    expect(pts[2].y).toBeCloseTo(0, 3);
  });

  it("detects hovered sphere within radius", () => {
    const spheres = [
      { id: 0, cx: -0.5, cy: 0, radius: 0.3, tint: "#ccc", track_count: 4, top_tracks: [] },
      { id: 1, cx: 0.5, cy: 0, radius: 0.3, tint: "#ccc", track_count: 4, top_tracks: [] },
    ];
    expect(findNearestSphere({ x: 0.45, y: 0.05 }, spheres)?.id).toBe(1);
    expect(findNearestSphere({ x: 0, y: 0.9 }, spheres)).toBeNull();
  });

  it("formats bounded ASCII progress bars", () => {
    expect(formatAsciiBar(0.5, 10)).toBe("█████░░░░░");
    expect(formatAsciiBar(1.4, 4)).toBe("████");
    expect(formatAsciiBar(-0.2, 4)).toBe("░░░░");
  });
});
