/**
 * Calm, refined Studio/0 architectural canvas backdrop:
 * - Cool luminous paper (#f7fbfd) with whisper-soft wide ambient territory washes
 *   (no noisy polka-dot measles competing with real track stars!).
 * - Crisp hairline architectural grid + subtle interactive translucent water ripples
 *   on clicks, flight-path strokes, and +2.5 / -2.5 shockwaves.
 */

export interface FieldSource {
  x: number;
  y: number;
  r: number;
  tint: string;
}

interface RippleRing {
  x: number;
  y: number;
  startedAt: number;
  maxRadius: number;
  color: string;
  duration: number;
}

export class AmbientWaterBackdrop {
  private ripples: RippleRing[] = [];

  splash(px: number, py: number, color = "#2e7bff", maxRadius = 110, duration = 0.95) {
    this.ripples.push({
      x: px,
      y: py,
      startedAt: performance.now(),
      maxRadius,
      color,
      duration,
    });
    if (this.ripples.length > 14) {
      this.ripples.shift();
    }
  }

  draw(
    ctx: CanvasRenderingContext2D,
    width: number,
    height: number,
    originX: number,
    originY: number,
    zoom: number,
    sources: FieldSource[],
    nowMs: number,
  ) {
    // 1. Crisp luminous Studio/0 paper base
    ctx.fillStyle = "#f7fbfd";
    ctx.fillRect(0, 0, width, height);

    // 2. Whisper-soft, wide luminous atmospheric color-field washes (zero dots!)
    const drift = Math.sin(nowMs / 3200) * 6;
    for (let i = 0; i < sources.length; i++) {
      const s = sources[i];
      const reach = s.r * 2.4;
      const g = ctx.createRadialGradient(
        s.x + drift * (i % 2 === 0 ? 1 : -1),
        s.y,
        s.r * 0.12,
        s.x,
        s.y,
        reach,
      );
      g.addColorStop(0, s.tint + "24");
      g.addColorStop(0.5, s.tint + "0d");
      g.addColorStop(1, s.tint + "00");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(s.x, s.y, reach, 0, Math.PI * 2);
      ctx.fill();
    }

    // 3. Subtle architectural graph-paper grid (clean hairlines, never loud)
    const minor = Math.max(20, Math.min(44, 28 * zoom));
    const major = minor * 4;

    const strokeGrid = (step: number, color: string) => {
      const sx = ((originX % step) + step) % step;
      const sy = ((originY % step) + step) % step;
      ctx.strokeStyle = color;
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = sx; x < width; x += step) {
        const rx = Math.round(x) + 0.5;
        ctx.moveTo(rx, 0);
        ctx.lineTo(rx, height);
      }
      for (let y = sy; y < height; y += step) {
        const ry = Math.round(y) + 0.5;
        ctx.moveTo(0, ry);
        ctx.lineTo(width, ry);
      }
      ctx.stroke();
    };

    strokeGrid(minor, "rgba(181, 206, 221, 0.24)");
    strokeGrid(major, "rgba(160, 192, 212, 0.42)");

    // Subtle micro-crosshair intersections on major grid corners
    const msx = ((originX % major) + major) % major;
    const msy = ((originY % major) + major) % major;
    ctx.strokeStyle = "rgba(18, 38, 58, 0.14)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let x = msx; x < width; x += major) {
      for (let y = msy; y < height; y += major) {
        const rx = Math.round(x) + 0.5;
        const ry = Math.round(y) + 0.5;
        ctx.moveTo(rx - 3, ry);
        ctx.lineTo(rx + 3, ry);
        ctx.moveTo(rx, ry - 3);
        ctx.lineTo(rx, ry + 3);
      }
    }
    ctx.stroke();

    // 4. Clean translucent water ripple rings on interaction
    this.ripples = this.ripples.filter((r) => (nowMs - r.startedAt) / 1000 < r.duration);
    for (const r of this.ripples) {
      const t = (nowMs - r.startedAt) / 1000 / r.duration;
      const ease = 1 - (1 - t) * (1 - t);
      ctx.save();
      ctx.strokeStyle = r.color;
      ctx.globalAlpha = (1 - t) * 0.35;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(r.x, r.y, 10 + ease * r.maxRadius, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
  }
}
