import type { Point2D, VibeSphere } from "../types/atlas";

export interface Viewport {
  width: number;
  height: number;
  panX: number;
  panY: number;
  zoom: number;
}

function baseScale(vp: Viewport): number {
  return Math.min(vp.width, vp.height) * 0.42 * vp.zoom;
}

export function worldToScreen(p: Point2D, vp: Viewport): Point2D {
  const s = baseScale(vp);
  return {
    x: vp.width / 2 + vp.panX + p.x * s,
    y: vp.height / 2 + vp.panY - p.y * s,
  };
}

export function screenToWorld(p: Point2D, vp: Viewport): Point2D {
  const s = baseScale(vp) || 1;
  return {
    x: (p.x - vp.width / 2 - vp.panX) / s,
    y: -(p.y - vp.height / 2 - vp.panY) / s,
  };
}

export function worldRadiusToScreen(r: number, vp: Viewport): number {
  return r * baseScale(vp);
}

export function resamplePolyline(points: Point2D[], count: number): Point2D[] {
  if (points.length === 0 || count <= 0) return [];
  if (points.length === 1 || count === 1) return [{ ...points[0] }];

  const cumLen: number[] = [0];
  for (let i = 1; i < points.length; i++) {
    const dx = points[i].x - points[i - 1].x;
    const dy = points[i].y - points[i - 1].y;
    cumLen.push(cumLen[i - 1] + Math.hypot(dx, dy));
  }
  const total = cumLen[cumLen.length - 1];
  if (total < 1e-6) {
    return Array.from({ length: count }, () => ({ ...points[0] }));
  }

  const out: Point2D[] = [];
  for (let k = 0; k < count; k++) {
    const target = (k / (count - 1)) * total;
    let seg = 0;
    while (seg < cumLen.length - 2 && cumLen[seg + 1] < target) {
      seg++;
    }
    const segLen = cumLen[seg + 1] - cumLen[seg] || 1;
    const t = Math.max(0, Math.min(1, (target - cumLen[seg]) / segLen));
    out.push({
      x: points[seg].x + (points[seg + 1].x - points[seg].x) * t,
      y: points[seg].y + (points[seg + 1].y - points[seg].y) * t,
    });
  }
  return out;
}

export function findNearestSphere(p: Point2D, spheres: VibeSphere[]): VibeSphere | null {
  let best: VibeSphere | null = null;
  let bestDist = Infinity;
  for (const s of spheres) {
    const d = Math.hypot(p.x - s.cx, p.y - s.cy);
    if (d <= s.radius && d < bestDist) {
      best = s;
      bestDist = d;
    }
  }
  return best;
}

export function formatAsciiBar(ratio: number, width = 10): string {
  const clamped = Math.max(0, Math.min(1, ratio));
  const filled = Math.round(clamped * width);
  return "█".repeat(filled) + "░".repeat(width - filled);
}
