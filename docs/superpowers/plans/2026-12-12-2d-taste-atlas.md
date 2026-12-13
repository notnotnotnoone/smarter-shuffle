# 2D Taste Atlas & Flight-Path Steering Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local Teenage Engineering × ASCII 2D Taste Atlas web app (starting with an interactive `/playground` sandbox, then wiring live Spotify Elastic Leash steering, phone Like/Dislike detection, and FastAPI/WebSocket backend).

**Architecture:** A React + TypeScript + Vite frontend renders a full-viewport high-DPI HTML5 Canvas 2D taste map with floating monospace ASCII telemetry HUD modules and a collapsible Engine Drawer. A thin FastAPI + WebSocket server (`server.py`) runs on `0.0.0.0:8787`, serving `frontend/dist/` and bridging `daemon.py`, `brain.py`, `galaxy.py`, and `store.py` for live steering and telemetry.

**Tech Stack:** React 19, TypeScript, Vite 6, Vitest, HTML5 Canvas 2D, Python 3.11, FastAPI, Uvicorn, NumPy, UMAP-learn, SQLite, Pytest.

## Global Constraints

- Aesthetic: Matte warm-chalk (`#F4F3EE`) canvas, dot-matrix grid (`#D8D6CE`), ink-black (`#141413`), secondary ink (`#6B6962`), hairline borders (`#D0CEC5`), Teenage Engineering signal orange (`#FF5500`), muted teal (`#0D9488`) for `+2.5` Like/Replay, vermilion (`#DC2626`) for `-2.5` Nuclear Dislike. Zero glossy/rainbow gradients.
- Routes: `/` (live atlas), `/playground` (standalone visual sandbox, with `/playgrounds` aliased to `/playground`).
- Reward taxonomy: Like/Replay = `+2.5`; Full listen (`>=80%`) = `+1.0`; Skip `15–60s` = `-0.3`; Skip `<=15s` = `-1.0` (temporary push, NOT blacklisted); Disliked Songs playlist = `-2.5` (permanent blacklist + massive repulsion).
- Elastic Leash physics: `0.70 * path_target_vec + 0.30 * live_rocchio_vec` when a flight path is active; advances one step per resolved track and clears cleanly at completion.
- Never block Spotify queue injection on embedding or UI failures; no LLM calls.

---

## File Map

- Create: `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/index.html`
- Create: `frontend/src/styles/tokens.css` — Teenage Engineering × ASCII design tokens and reset
- Create: `frontend/src/types/atlas.ts` — Shared TypeScript contract for galaxy, spheres, flight path, telemetry, and engine state
- Create: `frontend/src/lib/geometry.ts` + `frontend/src/lib/geometry.test.ts` — World↔screen transforms, smooth path resampling, hit testing
- Create: `frontend/src/components/TasteMapCanvas.tsx` — High-DPI Canvas 2D renderer + pan/zoom + freehand flight-path drawing + live vector/pulse animations
- Create: `frontend/src/components/StatusEngineBar.tsx` — Top-left status pill, ASCII progress bar, Engine Drawer toggle
- Create: `frontend/src/components/EngineDrawer.tsx` — Collapsible Seed/Disliked playlist + credentials + Start/Stop + log tail drawer
- Create: `frontend/src/components/FlightPathControls.tsx` — Bottom-left `[DRAW PATH]` / `[CLEAR]`, step stepper (`2–12`), Elastic Leash progress readout
- Create: `frontend/src/components/TelemetryRail.tsx` — Collapsible right rail: top-5 candidate radar with ASCII score bars + recent signal feed
- Create: `frontend/src/lib/mockTelemetry.ts` — Deterministic rich dataset and event simulator for `/playground`
- Create: `frontend/src/pages/PlaygroundPage.tsx` — Standalone `/playground` visual & interaction sandbox
- Create: `frontend/src/hooks/useAtlasSocket.ts` — Live REST + WebSocket hook with exponential backoff reconnect
- Create: `frontend/src/pages/LiveAtlasPage.tsx` — Live `/` page wired to `useAtlasSocket`
- Create: `frontend/src/App.tsx`, `frontend/src/main.tsx` — Client routing (`/`, `/playground`, `/playgrounds`)
- Modify: `galaxy.py` — 2D UMAP/PCA projection, abstract vibe-sphere clustering, `project_vector_2d`, `waypoint_2d_to_vector`
- Modify: `brain.py`, `pipeline.py` — `blend_with_leash` (70/30 Elastic Leash), full top-5 candidate telemetry receipts, blacklist filtering
- Modify: `store.py`, `daemon.py`, `main.py` — `blacklist` table, phone `+2.5` Like detection, `-2.5` Disliked playlist watcher, flight-path step progression, event callbacks
- Create: `server.py` — FastAPI REST + WebSocket server serving `frontend/dist/` on `0.0.0.0:8787`
- Create: `tests/test_galaxy_2d.py`, `tests/test_elastic_leash.py`, `tests/test_phone_signals.py`, `tests/test_server.py`

---

### Task 1: Scaffold Frontend, Design Tokens, Types & Geometry Utilities

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/tsconfig.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/index.html`
- Create: `frontend/src/styles/tokens.css`
- Create: `frontend/src/types/atlas.ts`
- Create: `frontend/src/lib/geometry.ts`
- Test: `frontend/src/lib/geometry.test.ts`

**Interfaces:**
- Produces:
  - Types in `frontend/src/types/atlas.ts`: `TrackNode`, `VibeSphere`, `Point2D`, `FlightPathState`, `CandidateReceipt`, `RewardEvent`, `NowPlayingState`, `EngineConfigSummary`, `AtlasState`, `GalaxyPayload`.
  - Functions in `frontend/src/lib/geometry.ts`: `worldToScreen(p, vp)`, `screenToWorld(p, vp)`, `resamplePolyline(points, count)`, `findNearestSphere(p, spheres)`, `formatAsciiBar(ratio, width)`.

- [ ] **Step 1: Scaffold `frontend/package.json`, `tsconfig.json`, `vite.config.ts`, and `index.html`**

Create `frontend/package.json`:
```json
{
  "name": "spotify-algo-atlas",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite --port 5173 --host",
    "build": "tsc -b && vite build",
    "test": "vitest run"
  },
  "dependencies": {
    "react": "^19.0.0",
    "react-dom": "^19.0.0"
  },
  "devDependencies": {
    "@types/react": "^19.0.0",
    "@types/react-dom": "^19.0.0",
    "@vitejs/plugin-react": "^4.3.4",
    "typescript": "^5.7.2",
    "vite": "^6.0.0",
    "vitest": "^3.0.0"
  }
}
```

Create `frontend/tsconfig.json`:
```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noEmit": true,
    "skipLibCheck": true
  },
  "include": ["src"]
}
```

Create `frontend/vite.config.ts`:
```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8787",
      "/ws": { target: "ws://127.0.0.1:8787", ws: true },
    },
  },
});
```

Create `frontend/index.html`:
```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>SPOTIFY ALGO // 2D TASTE ATLAS</title>
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link
      href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&display=swap"
      rel="stylesheet"
    />
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 2: Install frontend dependencies**

Run: `cd frontend; npm install`
Expected: `node_modules/` installed cleanly with exit code 0.

- [ ] **Step 3: Create `frontend/src/styles/tokens.css` and `frontend/src/types/atlas.ts`**

Create `frontend/src/styles/tokens.css`:
```css
:root {
  --bg-chalk: #f4f3ee;
  --bg-panel: #faf9f5;
  --bg-panel-muted: #ebe9e1;
  --grid-dot: #d8d6ce;
  --border-hair: #d0cec5;
  --border-strong: #141413;
  --ink-primary: #141413;
  --ink-secondary: #6b6962;
  --ink-muted: #9a978e;
  --signal-orange: #ff5500;
  --signal-teal: #0d9488;
  --signal-vermilion: #dc2626;
  --font-mono: "JetBrains Mono", "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

* {
  box-sizing: border-box;
}

html,
body,
#root {
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: var(--bg-chalk);
  color: var(--ink-primary);
  font-family: var(--font-mono);
  font-size: 12px;
  -webkit-font-smoothing: antialiased;
}

button,
input {
  font-family: inherit;
  font-size: inherit;
  color: inherit;
}

.te-panel {
  background: var(--bg-panel);
  border: 1px solid var(--border-hair);
  box-shadow: 0 1px 0 rgba(20, 20, 19, 0.06);
}

.te-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  background: var(--bg-panel);
  border: 1px solid var(--border-strong);
  cursor: pointer;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  font-weight: 600;
  transition: background 120ms ease, color 120ms ease;
}

.te-btn:hover {
  background: var(--bg-panel-muted);
}

.te-btn.active,
.te-btn.primary {
  background: var(--signal-orange);
  border-color: var(--signal-orange);
  color: #ffffff;
}

.te-btn.danger {
  border-color: var(--signal-vermilion);
  color: var(--signal-vermilion);
}

.te-btn.danger:hover {
  background: var(--signal-vermilion);
  color: #ffffff;
}

.te-tag {
  display: inline-block;
  padding: 1px 5px;
  border: 1px solid var(--border-hair);
  font-size: 10px;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
```

Create `frontend/src/types/atlas.ts`:
```ts
export interface Point2D {
  x: number;
  y: number;
}

export interface TrackNode {
  id: string;
  title: string;
  artist: string;
  x: number;
  y: number;
  sphere_id: number;
}

export interface VibeSphere {
  id: number;
  cx: number;
  cy: number;
  radius: number;
  tint: string;
  track_count: number;
  top_tracks: Array<{ id: string; title: string; artist: string }>;
}

export interface FlightPathState {
  active: boolean;
  raw_points: Point2D[];
  waypoints: Point2D[];
  steps: number;
  step_idx: number;
}

export interface CandidateReceipt {
  id: string;
  title: string;
  artist: string;
  x: number;
  y: number;
  score: number;
  cosine: number;
  yt_rank: number;
  novelty: number;
  wildcard: boolean;
  chosen: boolean;
}

export interface RewardEvent {
  id: string;
  track_id: string;
  title: string;
  artist: string;
  reward: number;
  kind: "like" | "replay" | "full" | "skip_meh" | "skip_ick" | "nuclear";
  x: number;
  y: number;
  ts: number;
}

export interface NowPlayingState {
  track_id: string;
  title: string;
  artist: string;
  progress_ms: number;
  duration_ms: number;
  is_playing: boolean;
}

export interface EngineConfigSummary {
  seed_playlist: string;
  disliked_playlist: string;
  client_id: string;
  has_client_secret: boolean;
  redirect_uri: string;
}

export interface GalaxyPayload {
  tracks: TrackNode[];
  spheres: VibeSphere[];
  config: EngineConfigSummary;
}

export interface AtlasState {
  engine_state: "idle" | "running" | "reconnecting";
  now_playing: NowPlayingState | null;
  magnet_2d: Point2D;
  rocchio_pull_2d: Point2D | null;
  flight_path: FlightPathState;
  candidates: CandidateReceipt[];
  recent_events: RewardEvent[];
  last_reason: string;
  logs: string[];
}
```

- [ ] **Step 4: Write failing geometry tests in `frontend/src/lib/geometry.test.ts`**

```ts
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
```

- [ ] **Step 5: Run Vitest to confirm failure**

Run: `cd frontend; npm test`
Expected: FAIL because `./geometry` does not exist yet.

- [ ] **Step 6: Implement `frontend/src/lib/geometry.ts`**

```ts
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
```

- [ ] **Step 7: Run Vitest to verify pass**

Run: `cd frontend; npm test`
Expected: PASS (4 tests passing).

- [ ] **Step 8: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/tsconfig.json frontend/vite.config.ts frontend/index.html frontend/src/styles/tokens.css frontend/src/types/atlas.ts frontend/src/lib/geometry.ts frontend/src/lib/geometry.test.ts
git commit -m "feat(frontend): scaffold React/Vite app, TE design tokens, types, and 2D geometry utils"
```

---

### Task 2: High-DPI 2D Taste Map Canvas (`TasteMapCanvas.tsx`)

**Files:**
- Create: `frontend/src/components/TasteMapCanvas.tsx`

**Interfaces:**
- Consumes: `TrackNode`, `VibeSphere`, `FlightPathState`, `CandidateReceipt`, `RewardEvent`, `Point2D` from `../types/atlas`; `worldToScreen`, `screenToWorld`, `worldRadiusToScreen`, `findNearestSphere`, `resamplePolyline` from `../lib/geometry`.
- Produces: `<TasteMapCanvas tracks spheres magnet rocchioPull flightPath candidates activePulse drawMode steps onCommitPath />`.

- [ ] **Step 1: Implement `frontend/src/components/TasteMapCanvas.tsx`**

Build the interactive HTML5 Canvas 2D renderer with:
- ResizeObserver + `window.devicePixelRatio` scaling for razor-sharp retina ink lines.
- Subtle dot-matrix grid (`·`) and faint axis hairline ticks (`+0.5`, `-0.5`) in warm chalk `#F4F3EE`.
- Abstract vibe-spheres rendered as flat translucent washes + thin dashed orbital rim; hovered sphere highlights its rim in `#141413` and pops a crisp floating track-preview card showing its `top_tracks` (no AI genre names).
- Track markers rendered as crisp miniature `×` ink marks (`#6B6962`, or `#141413` when inside hovered sphere).
- Freehand flight-path drawing when `drawMode` is true (or Shift+drag): smooth signal-orange `#FF5500` curve with numbered waypoint pips (`01`, `02`, ...) sampled via `resamplePolyline(points, steps)` and committed via `onCommitPath(rawPoints, waypoints)`.
- Pan (drag when not drawing) and scroll-wheel zoom centered on cursor.
- Live Taste Magnet (`◎`) smoothly lerping toward `magnet` with signal-orange crosshair, dashed Elastic Leash pull arrow toward `flightPath.waypoints[flightPath.step_idx]` (`70%`) and live reaction tug arrow toward `rocchioPull` (`30%`).
- Candidate Radar: top-5 `candidates` rendered as hollow `+` crosshairs with hairline dashed rays from `magnet`; chosen track highlighted in `#FF5500` with `[NEXT]` / `[WILD]` micro-label.
- Animated shockwave ring (`activePulse`: `#0D9488` for `+2.5` Like/Replay, `#DC2626` for `-2.5` Nuclear Dislike).
- Empty state centered crosshair (`[NO VECTORS YET — PRESS START IN ENGINE]`) when `tracks.length === 0`.

- [ ] **Step 2: Verify TypeScript compiles cleanly**

Run: `cd frontend; npx tsc --noEmit`
Expected: 0 TypeScript errors.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/TasteMapCanvas.tsx
git commit -m "feat(frontend): add high-DPI 2D TasteMapCanvas with vibe-spheres, flight-path drawing, and live vectors"
```

---

### Task 3: Teenage Engineering × ASCII HUD Modules & Engine Drawer

**Files:**
- Create: `frontend/src/components/StatusEngineBar.tsx`
- Create: `frontend/src/components/EngineDrawer.tsx`
- Create: `frontend/src/components/FlightPathControls.tsx`
- Create: `frontend/src/components/TelemetryRail.tsx`

**Interfaces:**
- Consumes: Types from `../types/atlas`, `formatAsciiBar` from `../lib/geometry`.
- Produces:
  - `<StatusEngineBar engineState nowPlaying drawerOpen onToggleDrawer />`
  - `<EngineDrawer open engineState config logs onSaveConfig onStart onStop onClose />`
  - `<FlightPathControls drawMode steps flightPath onToggleDraw onStepsChange onClearPath />`
  - `<TelemetryRail candidates recentEvents lastReason />`

- [ ] **Step 1: Create `StatusEngineBar.tsx` and `EngineDrawer.tsx`**

Implement:
- `StatusEngineBar.tsx`: Top-left floating `.te-panel` with `[● LIVE]` (orange dot) / `[○ IDLE]` / `[○ RECONNECTING]`, track title + artist, monospace ASCII progress bar `[██████░░░░ 01:42 / 03:24]`, and `[ENGINE ▾]` toggle button.
- `EngineDrawer.tsx`: Collapsible drawer below the top-left bar containing inputs for `Seed Playlist`, `Disliked Songs Playlist (-2.5)`, `Client ID`, `Client Secret`, `Redirect URI`, `[▶ START]` / `[■ STOP]` buttons, and a scrolling monospace live log tail.

- [ ] **Step 2: Create `FlightPathControls.tsx` and `TelemetryRail.tsx`**

Implement:
- `FlightPathControls.tsx`: Bottom-left `.te-panel` with `[DRAW PATH]` active orange toggle, `[CLEAR]` button, `STEPS [ - 06 + ]` stepper clamped to `2..12`, and Elastic Leash readout (`[STEP 02/06 ──► LEASH 70/30]` or `[FREE DRIFT ──► ROCCHIO]`).
- `TelemetryRail.tsx`: Collapsible right rail `.te-panel` with:
  - Header `[BRAIN TELEMETRY]` + collapse toggle.
  - **Next-Track Radar:** Top 5 candidates with `COS`, `YT`, `NOV` ASCII mini-bars, chosen indicator `──►`, and `[WILD]` badge when `wildcard === true`.
  - **Last Receipt:** Compact zero-LLM `lastReason` box.
  - **Recent Signal Feed:** Last 5 `recentEvents` color-coded (`+2.5 LIKE`, `+1.0 FULL`, `-1.0 SKIP`, `-2.5 NUCLEAR ☢`).

- [ ] **Step 3: Verify TypeScript compiles cleanly**

Run: `cd frontend; npx tsc --noEmit`
Expected: 0 TypeScript errors.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/StatusEngineBar.tsx frontend/src/components/EngineDrawer.tsx frontend/src/components/FlightPathControls.tsx frontend/src/components/TelemetryRail.tsx
git commit -m "feat(frontend): add TE x ASCII HUD modules, telemetry rail, and collapsible EngineDrawer"
```

---

### Task 4: Standalone `/playground` Visual Sandbox & App Routing

**Files:**
- Create: `frontend/src/lib/mockTelemetry.ts`
- Create: `frontend/src/pages/PlaygroundPage.tsx`
- Create: `frontend/src/hooks/useAtlasSocket.ts`
- Create: `frontend/src/pages/LiveAtlasPage.tsx`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/main.tsx`

**Interfaces:**
- Consumes: `TasteMapCanvas`, `StatusEngineBar`, `EngineDrawer`, `FlightPathControls`, `TelemetryRail`, `resamplePolyline`.
- Produces: Complete working `/playground` (and `/playgrounds` alias) and `/` routes in `frontend/`.

- [ ] **Step 1: Create `frontend/src/lib/mockTelemetry.ts`**

Create a rich, deterministic mock dataset with:
- 5 distinct abstract vibe-spheres (e.g., 45 real-feeling tracks spread cleanly in `[-0.85, 0.85]` with tasteful low-opacity flat tints: warm sand, pale sage, muted slate, soft terracotta, cool lavender-grey).
- Pre-populated candidate radar (5 tracks with realistic `cosine`, `yt_rank`, `novelty`, `score` values).
- Helper generators for simulating `+2.5 LIKE`, `-2.5 NUCLEAR DISLIKE`, `WILDCARD` chaos jump, and `ADVANCE FLIGHT STEP` along any drawn path.

- [ ] **Step 2: Create `frontend/src/pages/PlaygroundPage.tsx`**

Render the full 2D Taste Atlas experience using `mockTelemetry.ts` with a crisp bottom-center **Playground Simulation Strip** (`.te-panel`):
- `[PLAYGROUND // MOCK ENGINE]` badge + link to `/` (`[LIVE MODE ↗]`).
- One-click trigger buttons:
  - `[SIMULATE +2.5 LIKE]` (fires teal pulse, shifts magnet toward current track, logs event)
  - `[SIMULATE -2.5 NUCLEAR]` (fires vermilion shockwave, repels magnet violently away, logs `-2.5 NUCLEAR ☢`)
  - `[SIMULATE WILDCARD]` (flips candidate #4 to chosen `[WILD]` and jumps magnet)
  - `[ADVANCE FLIGHT STEP]` (steps active drawn path `step_idx + 1`, recomputes mock candidates near next waypoint)
  - `[DEMO FLIGHT PATH]` (auto-sketches a clean 6-step curve across 3 spheres so you can test immediately with 1 click!)

- [ ] **Step 3: Create `useAtlasSocket.ts`, `LiveAtlasPage.tsx`, `App.tsx`, and `main.tsx`**

- `useAtlasSocket.ts`: Fetches `GET /api/galaxy` + `GET /api/state`, connects `WS /ws` with exponential backoff (`1s -> 2s -> 4s -> 8s`), exposes `saveConfig`, `startEngine`, `stopEngine`, `commitFlightPath`, `clearFlightPath`.
- `LiveAtlasPage.tsx`: Wires `useAtlasSocket` to the exact same HUD + `TasteMapCanvas`, plus a `[PLAYGROUND ↗]` shortcut link.
- `App.tsx`: Reads `window.location.pathname` (and handles client navigation without needing react-router): `/playground` and `/playgrounds` render `<PlaygroundPage />`; everything else renders `<LiveAtlasPage />`.

- [ ] **Step 4: Build & test frontend**

Run: `cd frontend; npm test; npm run build`
Expected: Vitest passes and `frontend/dist/` builds with 0 errors.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/mockTelemetry.ts frontend/src/pages/PlaygroundPage.tsx frontend/src/hooks/useAtlasSocket.ts frontend/src/pages/LiveAtlasPage.tsx frontend/src/App.tsx frontend/src/main.tsx
git commit -m "feat(frontend): add /playground visual sandbox, mock telemetry simulator, and live atlas routing"
```

---

### Task 5: Upgrade `galaxy.py` for 2D Projection, Vibe-Spheres & Live Vector Mapping

**Files:**
- Modify: `galaxy.py`
- Test: `tests/test_galaxy_2d.py`

**Interfaces:**
- Produces in `galaxy.py`:
  - `build_galaxy_2d(tracks: list[dict]) -> dict` returning `{"tracks": [...], "spheres": [...]}` with normalized `[-1, 1]` coordinates and sphere high-D centroids (`_centroid` kept server-side or stripped in HTTP response).
  - `project_vector_2d(vec: list[float], tracks: list[dict], k: int = 5) -> dict` returning `{"x": float, "y": float}`.
  - `waypoint_2d_to_vector(x: float, y: float, spheres: list[dict], tracks: list[dict]) -> list[float]`.

- [ ] **Step 1: Write failing tests in `tests/test_galaxy_2d.py`**

```python
import numpy as np
import galaxy


def _fake_tracks(n=20):
    rng = np.random.default_rng(42)
    out = []
    for i in range(n):
        center = np.zeros(16)
        center[i % 3] = 1.0
        v = (center + rng.normal(0, 0.1, 16)).tolist()
        out.append({"id": f"t{i}", "title": f"Song {i}", "artist": f"Artist {i}", "vector": v})
    return out


def test_build_galaxy_2d_empty_and_sparse():
    assert galaxy.build_galaxy_2d([]) == {"tracks": [], "spheres": []}
    res = galaxy.build_galaxy_2d(_fake_tracks(3))
    assert len(res["tracks"]) == 3
    assert res["spheres"] == []


def test_build_galaxy_2d_clusters_and_normalizes():
    res = galaxy.build_galaxy_2d(_fake_tracks(24))
    assert len(res["tracks"]) == 24
    assert 2 <= len(res["spheres"]) <= 8
    for t in res["tracks"]:
        assert -1.01 <= t["x"] <= 1.01
        assert -1.01 <= t["y"] <= 1.01
        assert "sphere_id" in t


def test_project_and_waypoint_roundtrip_direction():
    tracks = _fake_tracks(18)
    g = galaxy.build_galaxy_2d(tracks)
    s0 = g["spheres"][0]
    w_vec = galaxy.waypoint_2d_to_vector(s0["cx"], s0["cy"], g["spheres"], g["tracks"])
    assert len(w_vec) == 16
    pos = galaxy.project_vector_2d(w_vec, g["tracks"])
    assert abs(pos["x"] - s0["cx"]) < 0.6
    assert abs(pos["y"] - s0["cy"]) < 0.6
```

- [ ] **Step 2: Run pytest to verify failure**

Run: `pytest tests/test_galaxy_2d.py -v`
Expected: FAIL with `AttributeError: module 'galaxy' has no attribute 'build_galaxy_2d'`.

- [ ] **Step 3: Implement `build_galaxy_2d`, `project_vector_2d`, and `waypoint_2d_to_vector` in `galaxy.py`**

Keep existing `dump_vectors` intact for backward compatibility with existing tests, and add the 2D projection + k-means clustering + k-NN live projection helpers.

- [ ] **Step 4: Run pytest to verify pass**

Run: `pytest tests/test_galaxy_2d.py -v`
Expected: PASS (all 3 tests passing, plus existing tests still pass).

- [ ] **Step 5: Commit**

```bash
git add galaxy.py tests/test_galaxy_2d.py
git commit -m "feat(galaxy): add 2D UMAP/PCA projection, abstract vibe-sphere clustering, and high-D waypoint mapping"
```

---

### Task 6: Elastic Leash Blending & Candidate Telemetry Receipts (`brain.py`, `pipeline.py`)

**Files:**
- Modify: `brain.py`
- Modify: `pipeline.py`
- Test: `tests/test_elastic_leash.py`

**Interfaces:**
- Produces in `brain.py`:
  - `blend_with_leash(rocchio_vec: list[float], path_target_vec: list[float] | None, path_weight: float = 0.70) -> list[float]`.
- Produces in `pipeline.py`:
  - `rank_and_pick(..., return_telemetry=False)` / telemetry receipt containing `candidates` (top 5 with `cosine`, `yt_rank`, `novelty`, `score`, `wildcard`, `chosen`) and `blacklist_ids` exclusion in `queue_next`.

- [ ] **Step 1: Write failing tests in `tests/test_elastic_leash.py`**

```python
import brain
import pipeline


def test_blend_with_leash_weights_path_70_30():
    rocchio = [1.0, 0.0, 0.0]
    path = [0.0, 1.0, 0.0]
    blended = brain.blend_with_leash(rocchio, path, path_weight=0.70)
    assert blended[1] > blended[0]
    assert brain.cosine(blended, path) > brain.cosine(blended, rocchio)


def test_blend_with_leash_passthrough_when_no_path():
    rocchio = [0.6, 0.8, 0.0]
    assert brain.blend_with_leash(rocchio, None) == rocchio


def test_rank_and_pick_returns_top5_telemetry_and_respects_blacklist(monkeypatch):
    monkeypatch.setattr("embed.get_vector", lambda title, artist: [1.0, 0.0] if "A" in title else [0.5, 0.5])
    cands = [
        {"yt_id": f"y{i}", "title": f"Song {chr(65+i)}", "artist": "Art"}
        for i in range(7)
    ]
    pick, reason = pipeline.rank_and_pick(cands, [1.0, 0.0], blacklist_titles={"Song A"})
    assert pick is not None
    assert pick["title"] != "Song A"
    assert "candidates" in reason
    assert len(reason["candidates"]) == 5
    assert all("cosine" in c and "yt_rank" in c and "novelty" in c for c in reason["candidates"])
```

- [ ] **Step 2: Run pytest to verify failure**

Run: `pytest tests/test_elastic_leash.py -v`
Expected: FAIL because `blend_with_leash` is missing.

- [ ] **Step 3: Implement `blend_with_leash` in `brain.py` and telemetry + blacklist filtering in `pipeline.py`**

- [ ] **Step 4: Run pytest to verify pass**

Run: `pytest tests/test_elastic_leash.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add brain.py pipeline.py tests/test_elastic_leash.py
git commit -m "feat(brain): add 70/30 Elastic Leash blending and top-5 candidate telemetry receipts"
```

---

### Task 7: Phone Like (`+2.5`), Disliked Playlist (`-2.5` + Blacklist), & Daemon Callbacks

**Files:**
- Modify: `store.py`
- Modify: `daemon.py`
- Modify: `main.py`
- Test: `tests/test_phone_signals.py`

**Interfaces:**
- Produces in `store.py`:
  - `add_blacklist(path: str, track_id: str, title: str = "", artist: str = "")`
  - `get_blacklist(path: str) -> set[str]`
- Produces in `daemon.py`:
  - `poll_loop(..., disliked_playlist_id: str = "", event_cb=None)` emitting `playback_tick`, `reward_event`, and `queue_decision` dicts.

- [ ] **Step 1: Write failing tests in `tests/test_phone_signals.py`**

```python
import store
import daemon


def test_blacklist_persistence(tmp_path):
    db = str(tmp_path / "test.db")
    store.init_db(db)
    store.add_blacklist(db, "track_bad", "Bad Song", "Bad Artist")
    assert "track_bad" in store.get_blacklist(db)


def test_detect_phone_like_and_nuclear_dislike(tmp_path):
    db = str(tmp_path / "test.db")
    store.init_db(db)
    events = []

    class FakeSP:
        def __init__(self):
            self.step = 0
        def current_playback(self):
            self.step += 1
            return {
                "item": {"id": "t1", "name": "Banger", "artists": [{"name": "DJ"}], "duration_ms": 180000},
                "progress_ms": 10000 * self.step,
                "context": {"uri": "spotify:playlist:seed1"},
            }
        def current_user_saved_tracks_contains(self, ids):
            return [self.step >= 2]
        def playlist_items(self, pid, limit=100):
            if self.step >= 2:
                return {"items": [{"track": {"id": "t_evil", "name": "Ew", "artists": [{"name": "Nope"}]}}]}
            return {"items": []}

    daemon.poll_loop(
        FakeSP(),
        "seed1",
        db_path=db,
        interval=0,
        max_iters=3,
        disliked_playlist_id="dislike1",
        event_cb=events.append,
    )
    kinds = [e.get("kind") for e in events if e.get("type") == "reward_event"]
    assert "like" in kinds
    assert "nuclear" in kinds
    assert "t_evil" in store.get_blacklist(db)
```

- [ ] **Step 2: Run pytest to verify failure**

Run: `pytest tests/test_phone_signals.py -v`
Expected: FAIL because `add_blacklist` / `disliked_playlist_id` / `event_cb` are not implemented yet.

- [ ] **Step 3: Implement blacklist table in `store.py`, Like/Nuclear detection + `event_cb` in `daemon.py`, and updated `SCOPE` in `main.py`**

- [ ] **Step 4: Run pytest to verify pass**

Run: `pytest tests/test_phone_signals.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add store.py daemon.py main.py tests/test_phone_signals.py
git commit -m "feat(daemon): add phone +2.5 Like detection, -2.5 Disliked playlist blacklist, and telemetry callbacks"
```

---

### Task 8: FastAPI + WebSocket Bridge (`server.py`) & End-to-End Verification

**Files:**
- Modify: `requirements.txt` (add `fastapi`, `uvicorn[standard]`, `httpx`)
- Create: `server.py`
- Test: `tests/test_server.py`

**Interfaces:**
- Produces in `server.py`:
  - FastAPI `app` with `GET /api/galaxy`, `GET /api/state`, `POST /api/config`, `POST /api/engine/start`, `POST /api/engine/stop`, `POST /api/flight-path`, `DELETE /api/flight-path`, `WS /ws`, and SPA fallback serving `frontend/dist/index.html` for `/` and `/playground`.

- [ ] **Step 1: Install FastAPI/Uvicorn and write failing tests in `tests/test_server.py`**

```python
from fastapi.testclient import TestClient
import server


def test_galaxy_state_and_flight_path_endpoints():
    client = TestClient(server.app)
    r = client.get("/api/galaxy")
    assert r.status_code == 200
    assert "tracks" in r.json() and "spheres" in r.json()

    r2 = client.post("/api/flight-path", json={
        "points": [{"x": -0.5, "y": 0.0}, {"x": 0.5, "y": 0.5}],
        "steps": 4,
    })
    assert r2.status_code == 200
    fp = r2.json()["flight_path"]
    assert fp["active"] is True
    assert fp["steps"] == 4
    assert len(fp["waypoints"]) == 4

    r3 = client.delete("/api/flight-path")
    assert r3.status_code == 200
    assert r3.json()["flight_path"]["active"] is False


def test_websocket_sends_initial_snapshot():
    client = TestClient(server.app)
    with client.websocket_connect("/ws") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "state_snapshot"
        assert "engine_state" in msg["payload"]
```

- [ ] **Step 2: Run pytest to verify failure**

Run: `pytest tests/test_server.py -v`
Expected: FAIL because `server.py` does not exist yet.

- [ ] **Step 3: Implement `server.py` and update `requirements.txt`**

- [ ] **Step 4: Run full backend + frontend test suites**

Run: `pytest -v` and `cd frontend; npm test; npm run build`
Expected: All Python and Vitest tests pass, `frontend/dist/` builds cleanly.

- [ ] **Step 5: Commit**

```bash
git add requirements.txt server.py tests/test_server.py
git commit -m "feat(server): add FastAPI + WebSocket bridge serving 2D Taste Atlas and Elastic Leash API"
```
