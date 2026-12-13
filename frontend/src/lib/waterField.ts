/**
 * Living dot-matrix color-field + 2D damped water wave engine
 * Inspired by Studio/0's field.ts / grid.ts:
 * - Each vibe-sphere emits its spectrum color into a 4x4 Bayer-dithered dot-matrix field.
 * - A lightweight 2D wave equation ripples on cursor movement, clicks, flight-path strokes,
 *   and +2.5 / -2.5 shockwaves, modulating dot radius and depth in real time.
 */

export interface FieldSource {
  x: number; // screen px
  y: number; // screen px
  r: number; // screen px radius
  rgb: [number, number, number];
}

// 4x4 Bayer ordered dither matrix normalized to [-0.5, 0.5]
const BAYER_4X4 = [
  0, 8, 2, 10,
  12, 4, 14, 6,
  3, 11, 1, 9,
  15, 7, 13, 5,
].map((v) => (v + 0.5) / 16 - 0.5);

export function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.replace("#", "").trim();
  if (clean.length === 3) {
    return [
      parseInt(clean[0] + clean[0], 16),
      parseInt(clean[1] + clean[1], 16),
      parseInt(clean[2] + clean[2], 16),
    ];
  }
  return [
    parseInt(clean.slice(0, 2), 16) || 46,
    parseInt(clean.slice(2, 4), 16) || 123,
    parseInt(clean.slice(4, 6), 16) || 255,
  ];
}

export class WaterColorField {
  cols = 0;
  rows = 0;
  cell = 16;
  private h = new Float32Array(0);
  private v = new Float32Array(0);

  resize(width: number, height: number, cell = 16) {
    this.cell = cell;
    const nextCols = Math.max(4, Math.ceil(width / cell) + 1);
    const nextRows = Math.max(4, Math.ceil(height / cell) + 1);
    if (nextCols === this.cols && nextRows === this.rows) return;
    this.cols = nextCols;
    this.rows = nextRows;
    this.h = new Float32Array(this.cols * this.rows);
    this.v = new Float32Array(this.cols * this.rows);
  }

  splash(px: number, py: number, strength = 1.1, radiusCells = 2.2) {
    if (!this.cols || !this.rows) return;
    const cx = px / this.cell;
    const cy = py / this.cell;
    const r = Math.ceil(radiusCells);
    const x0 = Math.max(1, Math.floor(cx - r));
    const x1 = Math.min(this.cols - 2, Math.ceil(cx + r));
    const y0 = Math.max(1, Math.floor(cy - r));
    const y1 = Math.min(this.rows - 2, Math.ceil(cy + r));
    for (let y = y0; y <= y1; y++) {
      for (let x = x0; x <= x1; x++) {
        const d = Math.hypot(x - cx, y - cy);
        if (d < radiusCells) {
          const w = 0.5 * (1 + Math.cos((Math.PI * d) / radiusCells));
          this.v[y * this.cols + x] += strength * w * 8.5;
        }
      }
    }
  }

  wake(x0: number, y0: number, x1: number, y1: number, strength = 0.35) {
    const dist = Math.hypot(x1 - x0, y1 - y0);
    if (dist < 2) return;
    const steps = Math.min(6, Math.max(1, Math.ceil(dist / (this.cell * 0.8))));
    for (let i = 1; i <= steps; i++) {
      const t = i / steps;
      this.splash(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, strength, 1.8);
    }
  }

  step(dt: number) {
    if (!this.cols || !this.rows) return;
    const clampedDt = Math.min(0.032, Math.max(0.004, dt));
    const c2 = 135; // wave speed^2
    const damp = Math.exp(-2.1 * clampedDt);
    const sink = Math.exp(-0.45 * clampedDt);
    const { cols, rows, h, v } = this;

    for (let y = 1; y < rows - 1; y++) {
      const row = y * cols;
      for (let x = 1; x < cols - 1; x++) {
        const idx = row + x;
        const lap = h[idx - 1] + h[idx + 1] + h[idx - cols] + h[idx + cols] - 4 * h[idx];
        v[idx] = (v[idx] + c2 * lap * clampedDt) * damp;
      }
    }
    for (let i = 0; i < h.length; i++) {
      h[i] = Math.max(-1.6, Math.min(1.6, (h[i] + v[i] * clampedDt) * sink));
    }
  }

  draw(
    ctx: CanvasRenderingContext2D,
    width: number,
    height: number,
    sources: FieldSource[],
    nowSec: number,
  ) {
    const { cols, rows, cell, h } = this;
    if (!cols || !rows) return;

    // 1. Crisp paper base + faint architectural grid lines
    ctx.fillStyle = "#f7fbfd";
    ctx.fillRect(0, 0, width, height);

    ctx.strokeStyle = "rgba(207, 223, 232, 0.38)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let c = 0; c <= cols; c++) {
      const x = c * cell + 0.5;
      ctx.moveTo(x, 0);
      ctx.lineTo(x, height);
    }
    for (let r = 0; r <= rows; r++) {
      const y = r * cell + 0.5;
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
    }
    ctx.stroke();

    // Major lines every 4 cells
    ctx.strokeStyle = "rgba(181, 206, 221, 0.52)";
    ctx.beginPath();
    for (let c = 0; c <= cols; c += 4) {
      const x = c * cell + 0.5;
      ctx.moveTo(x, 0);
      ctx.lineTo(x, height);
    }
    for (let r = 0; r <= rows; r += 4) {
      const y = r * cell + 0.5;
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
    }
    ctx.stroke();

    if (sources.length === 0) return;

    // 2. Quantized 4x4 Bayer-dithered living dot-matrix color field
    const paperR = 247;
    const paperG = 251;
    const paperB = 253;
    const half = cell * 0.5;

    for (let r = 0; r < rows; r++) {
      const py = r * cell + half;
      const rowOff = r * cols;
      const bRow = (r & 3) << 2;

      for (let c = 0; c < cols; c++) {
        const px = c * cell + half;
        const idx = rowOff + c;
        const wave = h[idx];

        // Accumulate weighted spectrum color & intensity from all spheres
        let wSum = 0;
        let rr = 0;
        let gg = 0;
        let bb = 0;
        let peak = 0;

        for (let s = 0; s < sources.length; s++) {
          const src = sources[s];
          const dx = px - src.x;
          const dy = py - src.y;
          const dist = Math.hypot(dx, dy);
          const reach = src.r * 2.55;
          const norm = dist / reach;
          const infl = Math.exp(-norm * norm * 1.85);
          if (infl > 0.015) {
            const w = infl * infl + 0.001;
            wSum += w;
            rr += src.rgb[0] * w;
            gg += src.rgb[1] * w;
            bb += src.rgb[2] * w;
            if (infl > peak) peak = infl;
          }
        }

        // Slow organic breathing tide
        const tide = 0.035 * Math.sin(nowSec * 0.8 + c * 0.14 + r * 0.11);
        const rawIntensity = Math.max(0, Math.min(1, peak * 0.88 + wave * 0.32 + tide));
        if (rawIntensity < 0.07) continue;

        const dither = BAYER_4X4[bRow | (c & 3)] * 0.16;
        const level = Math.max(0, Math.min(7, Math.floor((rawIntensity + dither) * 7.5)));
        if (level === 0) continue;

        const invW = wSum > 0 ? 1 / wSum : 1;
        const sr = rr * invW;
        const sg = gg * invW;
        const sb = bb * invW;

        const mix = 0.14 + (level / 7) * 0.62;
        const fr = Math.round(paperR + (sr - paperR) * mix);
        const fg = Math.round(paperG + (sg - paperG) * mix);
        const fb = Math.round(paperB + (sb - paperB) * mix);

        const dotRadius = Math.max(1.2, (0.14 + (level / 7) * 0.30 + Math.abs(wave) * 0.08) * cell);

        ctx.fillStyle = `rgb(${fr},${fg},${fb})`;
        ctx.beginPath();
        ctx.arc(px, py, dotRadius, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }
}
