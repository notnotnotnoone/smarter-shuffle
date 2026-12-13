# 3D Song Galaxy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the 2D taste atlas with a dark 3D song galaxy (systems, stars, planets, comets, belt) that animates every engine decision, fully demoable in `/playground` on mock data, and wired to the §6 contract on `/`.

**Architecture:** Pure TypeScript modules (contract types, orbit math, mock galaxy, mock engine, event reducer) carry all logic and tests. A React Three Fiber scene renders the galaxy from that state. Flat DOM overlays (top bar, decision log, next-track panel, engine drawer) sit on top. `/playground` drives the reducer from the mock engine; `/` drives it from WebSocket + REST.

**Tech Stack:** React 19, Vite 6, TypeScript, Vitest, `three`, `@react-three/fiber@9`, `@react-three/drei`, `@react-three/postprocessing`, React Bits `TS-CSS` components (plain CSS, no Tailwind).

**Spec:** `docs/superpowers/specs/2026-12-13-3d-song-galaxy-design.md` (read it before any task).

## Global Constraints

- Frontend only. Write no backend Python. All paths below are relative to `frontend/` unless they start with `docs/`.
- `@react-three/fiber@9` (pairs with React 19). No Tailwind: plain CSS only. Third-party UI comes from React Bits `-TS-CSS` variants, vendored into `src/vendor/`.
- Every color comes from CSS custom properties in `src/styles/tokens.css`. Canvas/three code reads them through `readToken(name)`. No library default colors ship.
- Overlays are flat panels with hairline borders and no gradients. Glow (bloom) exists only inside the 3D scene.
- No genre names. A system's label is `"<star title> — <star artist>"`.
- Planet limit is 40 per system. Songs past it render as belt, and the role is decided by the data (`role: "belt"`).
- Empty-library copy (fewer than 5 tracks), exactly: `No songs embedded yet — start the engine.`
- The mock engine emits exactly the §6 contract types. The playground and live pages share one reducer.
- Reduced motion (`prefers-reduced-motion: reduce`): no camera flights, no ripples, instant state changes with the same information.
- The camera's follow-now-playing toggle defaults to **on** on both pages.
- The repo has unrelated uncommitted work (`main.py`, `app_gui.py`, `build_exe.bat`, `build/`, `dist/`, `SpotifyAlgo.spec`). Never stage it. Use `git add` only on the files the task names.

## Review Focus

1. **Event ids missing from the galaxy** (a reward or decision for a track that has no planet): no crash; the log and panel still show it, and the beam/ripple is simply skipped. → Task 3 test `ignores unknown track ids in effects`.
2. **Degenerate systems** (a system holding only its star, or every song in one system): renders with no `NaN` positions. → Task 1 test `orbit_r 0 sits at minimum radius`, Task 2 test `single-track system has only a star`.
3. **Long, non-Latin or emoji titles**: they truncate with an ellipsis in the log, panel and hover label, and the layout never breaks. → Task 2 adds such tracks to the mock; Task 7 verification step screenshots them.
4. **Event bursts** (hammered buttons, autoplay): the log is capped at 50, recent events at 20, history at 12, and active scene effects at 8. → Task 3 test `caps lists`; Task 6 step for the effect cap.
5. **No WebGL** (old GPU, disabled): the page shows a plain message instead of a blank screen. → Task 5 step.

---

### Task 1: Contract types and orbit math

**Files:**
- Create: `src/types/galaxy.ts`, `src/lib/hash.ts`, `src/lib/orbit.ts`
- Test: `src/lib/orbit.test.ts`

**Interfaces:**
- Produces (`src/types/galaxy.ts`, copied from spec §6 and §11):
```ts
export type TrackRole = "star" | "planet" | "belt" | "comet";
export interface GalaxyTrack { id: string; title: string; artist: string; x: number; y: number; z: number;
  system_id: number; orbit_r: number; role: TrackRole; comet_systems?: [number, number]; }
export interface GalaxySystem { id: number; star_track_id: string; label: string; hue_index: number;
  x: number; y: number; z: number; size: number; }
export interface EngineConfigSummary { seed_playlist: string; disliked_playlist: string; client_id: string;
  has_client_secret: boolean; redirect_uri: string; }
export interface GalaxyPayload { tracks: GalaxyTrack[]; systems: GalaxySystem[]; config: EngineConfigSummary; }
export type RewardKind = "full" | "skip_meh" | "skip_ick" | "replay" | "like" | "nuclear";
export interface Candidate { track_id: string; title: string; artist: string; score: number; cosine: number;
  yt_rank: number; novelty: number; }
export interface QueueDecision { id: string; ts: number; candidates: Candidate[]; // top 5
  chosen: Candidate & { wildcard: boolean }; reason_text: string; }
export interface RewardEvent { id: string; ts: number; track_id: string; title: string; artist: string;
  kind: RewardKind; reward: number; at_ms?: number; }
export interface NowPlaying { track_id: string; title: string; artist: string; progress_ms: number;
  duration_ms: number; is_playing: boolean; }
export interface RouteState { active: boolean; system_ids: number[]; step_idx: number; }
export type EngineStatus = "idle" | "running" | "reconnecting";
export interface EngineSnapshot { engine_state: EngineStatus; now_playing: NowPlaying | null; route: RouteState;
  last_decision: QueueDecision | null; recent_events: RewardEvent[]; blacklist: string[]; logs: string[]; }
export type WsEnvelope =
  | { type: "state_snapshot"; payload: Partial<EngineSnapshot> }
  | { type: "playback_tick"; payload: NowPlaying }
  | { type: "queue_decision"; payload: QueueDecision }
  | { type: "reward_event"; payload: RewardEvent }
  | { type: "planet_added"; payload: GalaxyTrack }
  | { type: "log_line"; payload: string };
```
- Produces (`src/lib/hash.ts`): `hashUnit(id: string, salt: number): number` returns a deterministic value in [0, 1) (FNV-1a or similar).
- Produces (`src/lib/orbit.ts`):
  - `orbitRadius(orbit_r: number, systemSize: number): number` = `systemSize * (0.25 + 0.75 * clamp01(orbit_r))`. Treat `NaN` as 0.
  - `orbitPose(trackId: string): { phase: number; tiltX: number; tiltZ: number; speed: number }`: phase in [0, 2π) from `hashUnit(id,1)`; tilts within ±0.35 rad from salts 2 and 3; `speed` is the builder's choice, slower for larger radius.
  - `planetPosition(track: GalaxyTrack, system: GalaxySystem, tSec: number): [number, number, number]`: system center plus a point on a circle of `orbitRadius` in the tilted plane at angle `phase + speed * tSec`.

- [ ] **Step 1: Write the failing tests** in `src/lib/orbit.test.ts`:
  - `distance to system center equals orbitRadius at any time`: for t ∈ {0, 7.3, 1000}, `|planetPosition − center|` ≈ `orbitRadius(track.orbit_r, system.size)` (precision 1e-6).
  - `orbit_r 0 sits at minimum radius`: radius = `0.25 * size`, and no `NaN` for `orbit_r = NaN`.
  - `pose is stable per id and differs across ids`: same id gives the same pose; `"a"` and `"b"` give different phases.
  - `hashUnit stays in [0,1)` across 1,000 ids.
- [ ] **Step 2: Run** `npx vitest run src/lib/orbit.test.ts`. Expected: FAIL (modules missing).
- [ ] **Step 3: Implement** `src/types/galaxy.ts`, `src/lib/hash.ts` and `src/lib/orbit.ts` per the Interfaces.
- [ ] **Step 4: Run** `npx vitest run src/lib/orbit.test.ts`. Expected: PASS.
- [ ] **Step 5: Commit** `git add src/types/galaxy.ts src/lib/hash.ts src/lib/orbit.ts src/lib/orbit.test.ts && git commit -m "feat(galaxy): contract types and orbit math"`

### Task 2: Mock galaxy generator

**Files:**
- Create: `src/lib/rng.ts`, `src/lib/mockGalaxy.ts`
- Test: `src/lib/mockGalaxy.test.ts`

**Interfaces:**
- Consumes: Task 1 types.
- Produces: `mulberry32(seed: number): () => number` in `rng.ts`; `generateMockGalaxy(opts: { seed: number; size: "normal" | "large" | "empty" }): GalaxyPayload` in `mockGalaxy.ts`.

Rules for the generator:
- Reuse the six cluster seeds (names, artists, words) from the current `src/lib/mockTelemetry.ts`. Spread systems across 3D space.
- Normal: uneven systems totaling ~228 tracks plus ~18 comets. Large: at least 2,000 tracks. Empty: 3 tracks and no systems.
- In each system, pick one star. Its `orbit_r` is 0. Other `orbit_r` values are random, uneven and normalized per system to [0, 1]. The 40 lowest become `planet` and the rest `belt`.
- Comets carry two different `comet_systems`; their `system_id` is the first of the two.
- `hue_index` is the system's index modulo the palette length (6).
- Include at least one long title (60+ characters), one non-Latin title (e.g. `夜に駆ける — YOASOBI`) and one title with an emoji.
- Add one system holding only its star (a single track) to cover degenerate systems.

- [ ] **Step 1: Write the failing tests:**
  - `is deterministic for a seed`: two calls with seed 7 are deep-equal.
  - `each system has exactly one star matching star_track_id`, and `label === \`${title} — ${artist}\`` of that star.
  - `orbit_r is within [0,1] and planets per system <= 40`.
  - `systems are uneven`: the set of per-system track counts has more than 3 distinct values.
  - `comets reference two different systems`.
  - `large has >= 2000 tracks and uses belt`.
  - `empty has < 5 tracks and no systems`.
  - `single-track system has only a star`.
- [ ] **Step 2: Run** `npx vitest run src/lib/mockGalaxy.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement** `rng.ts` and `mockGalaxy.ts`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `git add src/lib/rng.ts src/lib/mockGalaxy.ts src/lib/mockGalaxy.test.ts && git commit -m "feat(galaxy): realistic mock galaxy generator"`

### Task 3: Engine reducer and plain-words copy

**Files:**
- Create: `src/lib/engineView.ts`, `src/lib/describe.ts`
- Test: `src/lib/engineView.test.ts`, `src/lib/describe.test.ts`

**Interfaces:**
- Consumes: Task 1 types.
- Produces (`engineView.ts`):
```ts
export interface SceneEffect { id: string; kind: "candidates" | "beam" | "push" | "pull" | "reject" | "added";
  track_ids: string[]; from_track_id?: string; startedAt: number; }
export interface EngineView { galaxy: GalaxyPayload; snapshot: EngineSnapshot; history: string[];
  decisions: QueueDecision[]; effects: SceneEffect[]; }
export function initialView(galaxy: GalaxyPayload): EngineView;
export function reduce(view: EngineView, msg: WsEnvelope, now: number): EngineView;
export const LIMITS = { logs: 50, events: 20, decisions: 20, history: 12, effects: 8 };
```
- Produces (`describe.ts`): `describeReward(ev: RewardEvent): string`, `describeDecision(d: QueueDecision): string`, `formatClock(ms: number): string` (`m:ss`).

Reducer rules:
- `playback_tick`: sets `now_playing`. When the track changes, push it to `history`.
- `queue_decision`: prepend to `decisions`, set `last_decision`, add a `candidates` effect (the 5 ids) and a `beam` effect from `now_playing.track_id` to `chosen.track_id`.
- `reward_event`: prepend to `recent_events`. Kinds `skip_*` → `push`; `like` and `replay` → `pull`; `nuclear` → `reject`, and add the id to `blacklist`.
- `planet_added`: append the track to `galaxy.tracks` (ignore it if the id already exists) and add an `added` effect.
- `log_line`: append to `logs`.
- `state_snapshot`: merge into the snapshot.
- Effects for track ids that are not in `galaxy.tracks` are dropped. Lists are capped at `LIMITS`, keeping the newest.

Copy (exact):
| Kind | Text |
|---|---|
| `full` | `played full → more of this` |
| `skip_ick` | `skipped at {m:ss} → steer away` |
| `skip_meh` | `skipped at {m:ss} → less of this sound` |
| `replay` | `replayed → more of this, strongly` |
| `like` | `liked → pull toward this system` |
| `nuclear` | `added to Disliked → never again` |
| decision | `{n} checked · picked {title} ({score to 2 decimals})` |
| wildcard decision | `{n} checked · wildcard pick {title}` |

When `at_ms` is missing, skips omit ` at {m:ss}`.

- [ ] **Step 1: Write the failing tests:**
  - One test per envelope type asserting the rules above.
  - `nuclear blacklists the track`.
  - `ignores unknown track ids in effects`: a decision whose chosen id is unknown still lands in `decisions` but adds no `beam`.
  - `caps lists`: 100 log lines leave 50, the newest kept.
  - `planet_added is idempotent`.
  - In `describe.test.ts`, one assertion per copy row, plus `formatClock(8000) === "0:08"`.
- [ ] **Step 2: Run** `npx vitest run src/lib/engineView.test.ts src/lib/describe.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement** both modules.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `git add src/lib/engineView.ts src/lib/describe.ts src/lib/engineView.test.ts src/lib/describe.test.ts && git commit -m "feat(galaxy): engine event reducer and plain-words copy"`

### Task 4: Mock engine and demo script

**Files:**
- Create: `src/lib/mockEngine.ts`
- Test: `src/lib/mockEngine.test.ts`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces:
```ts
export type MockAction =
  | { t: "decide"; wildcard?: boolean } | { t: "play" } | { t: "skip"; early: boolean }
  | { t: "replay" } | { t: "like" } | { t: "dislike" } | { t: "hop" } | { t: "new_planet" }
  | { t: "route"; system_ids: number[] } | { t: "clear_route" } | { t: "status"; status: EngineStatus };
export function createMockEngine(galaxy: GalaxyPayload, seed: number): {
  run(action: MockAction, view: EngineView): WsEnvelope[]; };
export const DEMO_SCRIPT: Array<{ atMs: number; action: MockAction }>;
```
- `decide` picks 5 candidates from the current system, mostly near the now-playing planet. With `wildcard`, the chosen track is outside the 5 and in another system.
- `play` emits `playback_tick` for the last decision's chosen track.
- `hop` makes the next decision target another system.
- `new_planet` emits a `planet_added` for a new track with `role: "planet"` before deciding on it.
- `route` advances `route.step_idx` on each `play`.

- [ ] **Step 1: Write the failing tests:**
  - `decide emits a queue_decision with 5 candidates`.
  - `wildcard chosen is not among candidates`.
  - `dislike emits nuclear for now playing`.
  - `DEMO_SCRIPT spans 55–65 s and includes decide, skip, like, dislike, a wildcard decide and a hop`.
  - `running the whole script through reduce never throws and plays tracks in at least 2 systems`.
- [ ] **Step 2: Run** `npx vitest run src/lib/mockEngine.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement** `mockEngine.ts`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `git add src/lib/mockEngine.ts src/lib/mockEngine.test.ts && git commit -m "feat(galaxy): mock engine and 60s demo script"`

### Task 5: Galaxy scene

**Files:**
- Modify: `package.json` (add deps)
- Create: `src/scene/GalaxyScene.tsx`, `src/scene/Systems.tsx`, `src/scene/Planets.tsx`, `src/scene/Belt.tsx`, `src/scene/Comets.tsx`, `src/scene/CameraRig.tsx`, `src/scene/HoverLabel.tsx`, `src/lib/tokens.ts`, `src/hooks/useReducedMotion.ts`, `src/lib/webgl.ts`
- Modify: `src/styles/tokens.css` (rewrite the dark palette), `src/pages/PlaygroundPage.tsx` (temporarily replaced by a bare scene on `generateMockGalaxy({seed:1,size:"normal"})`)

**Interfaces:**
- Consumes: Tasks 1, 2 (`planetPosition`, `GalaxyPayload`).
- Produces:
  - `<GalaxyScene view={EngineView} frozen={boolean} follow={boolean} routeMode={boolean} onSystemClick={(id:number)=>void} onHoverTrack={(t:GalaxyTrack|null)=>void} />`, a full-viewport `<Canvas>`.
  - `readToken(name: string): string`.
  - `useReducedMotion(): boolean`, live via `matchMedia` change events.
  - `hasWebGL(): boolean`.

Scene requirements, mapping to spec §3/§5/§7:
- Background `--space` (near-black, not #000). Drei `Stars` are very faint.
- Systems: star = an emissive sphere sized by `system.size`, colored `--hue-{hue_index}`, glowing via `Bloom`. Orbit hairlines (`Line`) appear only for planets.
- Planets: one `Instances` per system. Positions are updated per frame from `planetPosition`. Color is the system hue, and size is small.
- Belt: `Points` per system, dim. Comets oscillate between their two systems' centers.
- `CameraRig` uses Drei `CameraControls`. Clicking a system flies to it (instant when reduced motion is on). `follow` keeps the now-playing planet framed.
- When `frozen`, motion stops (time does not advance).
- `PerformanceMonitor` + `AdaptiveDpr`: on decline, turn off belts first, then bloom.
- `HoverLabel`: Drei `Html` showing title, artist and system label. Long text truncates with an ellipsis at 32ch.
- If `hasWebGL()` is false, render `<p class="no-webgl">This needs WebGL to draw the galaxy.</p>`.

- [ ] **Step 1: Install** with `npm i three @react-three/fiber@9 @react-three/drei @react-three/postprocessing postprocessing && npm i -D @types/three`. Expected: exit 0.
- [ ] **Step 2: Rewrite `tokens.css`** with `--space`, `--ink`, `--ink-soft`, `--hairline`, `--panel`, `--hue-0` … `--hue-5`, `--accent-wild`, `--accent-reject`, mono and sans font stacks, and spacing and radius scales. The values are the builder's choice within spec §5.
- [ ] **Step 3: Implement** the scene files and the temporary playground mount.
- [ ] **Step 4: Verify** with `npm run build` (exit 0) and `npx vitest run` (all pass). Then start `npm run dev`, open `http://localhost:5173/playground` in the browser pane and take a screenshot. Expected: six-plus colored systems with glowing stars, orbiting planets, comets moving, and no console errors. Click a system: the camera flies to it.
- [ ] **Step 5: Commit** `git add package.json package-lock.json src/scene src/lib/tokens.ts src/lib/webgl.ts src/hooks/useReducedMotion.ts src/styles/tokens.css src/pages/PlaygroundPage.tsx && git commit -m "feat(galaxy): 3D galaxy scene"`

### Task 6: Engine effects and route in the scene

**Files:**
- Create: `src/scene/EngineFx.tsx`, `src/scene/RouteLine.tsx`
- Modify: `src/scene/GalaxyScene.tsx`, `src/scene/Planets.tsx`

**Interfaces:**
- Consumes: `EngineView.effects`, `history`, `snapshot.now_playing`, `snapshot.blacklist`, `snapshot.route`, `last_decision.chosen.wildcard` (Task 3).
- Produces: no new exports; `GalaxyScene` renders `<EngineFx/>` and `<RouteLine/>`.

Each row of the spec §3 event table maps to:
| Spec row | Rendering |
|---|---|
| candidates | The 5 planets pulse their glow |
| beam | A line grows from the from-planet to the chosen planet; the camera eases toward it when follow is on |
| now playing | That planet is lit and scaled up 1.6× |
| history | A fading trail through the `history` planets, newest brightest |
| push / pull / reject | Ripple rings at the planet's system, expanding outward (push), contracting inward (pull), or sharp red (`--accent-reject`) |
| blacklist | Those planets render at 25% opacity, permanently |
| wildcard | A distinct ring marker in `--accent-wild` on the chosen planet |
| added | The new planet scales in from 0 |
| route | A dotted line through the route stars, with the current step's star emphasized |

Effects expire after 2.5 s and are capped at `LIMITS.effects`. With reduced motion, ripples and beam growth are skipped: final states show instantly.

- [ ] **Step 1: Implement** `EngineFx.tsx` and `RouteLine.tsx` and wire them in.
- [ ] **Step 2: Temporarily wire** the playground to `createMockEngine` + `reduce`, with throwaway buttons for each action.
- [ ] **Step 3: Verify** in the browser pane: trigger each table row and screenshot it. Hammer `decide` 30 times quickly: frame rate holds and there are no more than 8 effects on screen. Expected: every row visibly distinct; no console errors.
- [ ] **Step 4: Run** `npm run build && npx vitest run`. Expected: exit 0, all pass.
- [ ] **Step 5: Commit** `git add src/scene src/pages/PlaygroundPage.tsx && git commit -m "feat(galaxy): engine effects and route line"`

### Task 7: Overlays

**Files:**
- Create: `src/vendor/` (React Bits `AnimatedList`, `DecryptedText`, `CountUp`, all `-TS-CSS`), `src/ui/TopBar.tsx`, `src/ui/DecisionLog.tsx`, `src/ui/NextTrackPanel.tsx`, `src/ui/overlays.css`
- Move + modify: `src/components/EngineDrawer.tsx` → `src/ui/EngineDrawer.tsx` (import types from `src/types/galaxy.ts`, restyle to the tokens, add a `Rebuild galaxy` button calling the new `onRebuild` prop)

**Interfaces:**
- Consumes: `EngineView` (Task 3), `describeReward`, `describeDecision`, `formatClock`.
- Produces:
  - `<TopBar status={EngineStatus} nowPlaying={NowPlaying|null} follow={boolean} onToggleFollow={()=>void} onOpenEngine={()=>void} />`
  - `<DecisionLog decisions={QueueDecision[]} events={RewardEvent[]} />`: merged and sorted newest first. Each row is `hh:mm  title  description`; new rows slide in (AnimatedList), and the latest decision text decrypts in (DecryptedText). Shown when reduced motion is off.
  - `<NextTrackPanel decision={QueueDecision|null} />`: the 5 rows with score/cosine/yt/novelty (CountUp on score). The chosen row is marked; a wildcard chosen track is shown as an extra 6th row tagged `WILD`.
  - `<EngineDrawer …existing props… onRebuild={()=>void} />`

Vendoring: fetch `https://reactbits.dev/r/<Name>-TS-CSS` (registry JSON) and copy each `files[].content` into `src/vendor/<Name>/`. Install any deps it lists (for example `motion`). Replace every hard-coded color in the vendored CSS with token variables.

Layout follows the spec §4 sketch. Panels use `--panel` with a 1px `--hairline` border and no shadows or gradients. Titles truncate with an ellipsis.

- [ ] **Step 1: Vendor** the three components and retheme them.
- [ ] **Step 2: Implement** `TopBar`, `DecisionLog` and `NextTrackPanel`, and move/restyle `EngineDrawer`.
- [ ] **Step 3: Mount** them in the playground over the scene.
- [ ] **Step 4: Verify** in the browser pane: run 10 mock actions, including a wildcard, and screenshot. Expected: log rows read exactly like the Task 3 copy; the WILD row appears; the long, non-Latin and emoji titles truncate cleanly; nothing overlaps at 1280×720 and 1920×1080.
- [ ] **Step 5: Run** `npm run build && npx vitest run`. Expected: exit 0, all pass.
- [ ] **Step 6: Commit** `git add src/vendor src/ui package.json package-lock.json src/pages/PlaygroundPage.tsx && git rm src/components/EngineDrawer.tsx && git commit -m "feat(galaxy): top bar, decision log, next-track panel, engine drawer"`

### Task 8: Playground page

**Files:**
- Modify: `src/pages/PlaygroundPage.tsx` (final version)
- Create: `src/ui/PlaygroundControls.tsx`, `src/hooks/usePlaygroundEngine.ts`

**Interfaces:**
- Consumes: Tasks 2–7.
- Produces: `usePlaygroundEngine(size: "normal"|"large"|"empty"): { view: EngineView; run(a: MockAction): void; autoplay: boolean; setAutoplay(on: boolean): void; }`. Autoplay walks `DEMO_SCRIPT` with timers, loops, and stops when toggled off.

The controls panel is collapsible so it can be hidden while recording. It contains:
- action buttons: decide, wildcard, play, skip early, skip late, replay, like, dislike, new planet
- route mode: click 2–6 systems, then Set route / Clear
- a dataset switch: normal / large / empty
- a status switch: running / idle / reconnecting (reconnecting freezes the scene)
- the Demo autoplay toggle

The empty dataset shows the exact empty copy over a faint starfield.

- [ ] **Step 1: Implement** the hook, controls and page.
- [ ] **Step 2: Verify** in the browser pane, with screenshots of:
  - a full autoplay loop
  - large mode, with an FPS readout from Drei `<Stats/>` (shown only with `?stats=1`) holding ≥ 50 at 1920×1080
  - empty mode, showing the exact copy
  - reconnecting, with motion frozen
  - reduced motion, emulated with the browser pane's `prefers-reduced-motion`, showing no flights or ripples
- [ ] **Step 3: Run** `npm run build && npx vitest run`. Expected: exit 0, all pass.
- [ ] **Step 4: Commit** `git add src/pages/PlaygroundPage.tsx src/ui/PlaygroundControls.tsx src/hooks/usePlaygroundEngine.ts && git commit -m "feat(galaxy): playground with controls and demo autoplay"`

### Task 9: Live page and cleanup

**Files:**
- Create: `src/hooks/liveApi.ts`, `src/hooks/useLiveEngine.ts`, `src/pages/LiveGalaxyPage.tsx`
- Test: `src/hooks/liveApi.test.ts`
- Modify: `src/App.tsx` (`/` → `LiveGalaxyPage`; `/playground` and `/playgrounds` → `PlaygroundPage`)
- Delete: `src/components/TasteMapCanvas.tsx`, `FlightPathControls.tsx`, `StatusEngineBar.tsx`, `TelemetryRail.tsx`, `src/pages/LiveAtlasPage.tsx`, `src/hooks/useAtlasSocket.ts`, `src/lib/mockTelemetry.ts`, `src/lib/waterField.ts`, `src/lib/geometry.ts`, `src/lib/geometry.test.ts`, `src/types/atlas.ts`

**Interfaces:**
- Consumes: Task 3 `reduce`; spec §6 endpoints.
- Produces:
  - `useLiveEngine(): { view: EngineView; saveConfig(cfg); start(); stop(); setRoute(system_ids: number[]); clearRoute(); rebuild(); }`
  - In `src/hooks/liveApi.ts`: `parseEnvelope(raw: string): WsEnvelope | null` and `routeBody(system_ids: number[]): { system_ids: number[] }`.

Behavior:
- On load and after each reconnect, call `GET /api/galaxy` + `GET /api/state` and reinitialize the view.
- Messages from `/ws` go through `parseEnvelope` → `reduce`. Keep the existing backoff of 1→2→4→8 s, setting `engine_state` to `"reconnecting"` while it is down.
- Endpoints: `POST /api/flight-path` with `routeBody`, `DELETE /api/flight-path`, `POST /api/galaxy/rebuild`, `POST /api/config`, `POST /api/engine/start|stop`.
- With no server, the page shows the empty-library copy and the reconnecting status. It never shows a blank page.

- [ ] **Step 1: Write the failing tests:** `parseEnvelope` returns null for malformed JSON, an unknown type, or a missing payload, and returns the envelope for each of the 6 valid types. `routeBody([2,0,4])` deep-equals `{system_ids:[2,0,4]}`.
- [ ] **Step 2: Run** `npx vitest run src/hooks/liveApi.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement** `liveApi.ts`, `useLiveEngine.ts`, `LiveGalaxyPage.tsx` and the `App.tsx` routes. Delete the old files.
- [ ] **Step 4: Verify:** `npm run build` exits 0; `npx vitest run` passes; `grep -r "atlas\|TasteMap\|waterField" src` finds nothing. Open `http://localhost:5173/` with no backend: reconnecting status plus the empty copy, and no console errors except the expected failed fetches.
- [ ] **Step 5: Commit** `git add -A src && git commit -m "feat(galaxy): live page on the v2 contract; remove 2D atlas"`. This stages only `frontend/src`; run it from `frontend/`.

### Task 10: Final verification

- [ ] **Step 1:** Re-read spec §3 (event table), §4 (layout), §7 (states) and §9 (playground). For each item, open `/playground`, reproduce it and screenshot it, and record pass or fail in a checklist at the end of this plan file.
- [ ] **Step 2:** `npm run build && npx vitest run`. Expected: exit 0, all pass.
- [ ] **Step 3:** Commit the checklist with `git add docs/superpowers/plans/2026-12-13-3d-song-galaxy.md && git commit -m "docs: galaxy verification checklist"`.

---

## Verification checklist (2026-12-13)

Checked in the browser pane on `/playground` (and `/` with no backend). Each item was screenshotted during Tasks 6–10.

**§3 engine moments**
- [x] Considering candidates: 5 candidate planets get pulsing rings.
- [x] Decision made: a green beam grows from the current song to the chosen planet, including across systems; follow flies the camera to the new song's system.
- [x] Now playing: the planet is enlarged (1.6×) with a live-green ring.
- [x] Play history: a fading trail links played songs, including hops between systems.
- [x] Skip: push ripples at the planet's system (skipped under reduced motion).
- [x] Replay / Like: pull ripples at the planet's system.
- [x] Disliked-playlist add: red reject ripples; the planet stays dimmed (blacklist at 22%).
- [x] Wildcard pick: a yellow marker ring, plus the WILD row in the panel and the WILD tag in the log.
- [x] Comets drift between their two systems; large mode renders the farther songs as belts.

**§4 layout**
- [x] Top bar: status (Live / Idle / Reconnecting), now playing with progress, Follow toggle, Engine button.
- [x] Decision log: newest first, slide-in rows, exact Task 3 copy; long, non-Latin and emoji titles truncate on one line.
- [x] Next-track panel: 5 candidates, score with count-up, closeness / popularity / novelty bars, pick marked, WILD 6th row.
- [x] Engine drawer: seed and disliked playlists, credentials, Save / Start / Stop / Rebuild galaxy, log tail; Esc closes it.
- [x] Hovering a planet shows title, artist and "<star> system"; comets read "comet · between systems".
- [x] Clicking a system flies the camera to it. Follow is on by default.
- [x] Route: click 2–6 systems, then Set route; a dashed line runs through the stars with the current step emphasized; Clear removes it.
- [x] No overlap at 1280×720 or 1920×1080.

**§7 states**
- [x] Empty library: starfield plus "No songs embedded yet — start the engine." Every action button is safe in this state.
- [x] Reconnecting: the scene freezes (identical frames 3 s apart) and the status shows Reconnecting.
- [x] Idle: the galaxy keeps orbiting and the top bar shows Idle.
- [x] Low-power: resolution steps down first (1.5 → 1.25 → 1), then bloom, orbits and belts drop; it recovers on incline.
- [x] Reduced motion: no ripples or flights; state changes still show (rings, now-playing marker).

**§9 playground**
- [x] Demo autoplay loops `DEMO_SCRIPT` (decisions, skip, like, dislike, hop, new planet) hands-free.
- [x] Large mode (~2,000 tracks) holds 52 FPS at 1920×1080 with bloom on.
- [x] Controls panel collapses to a single "Controls" tab for recording.

**Live page (`/`) without a backend:** status shows Reconnecting, the empty copy shows, and the console has only the expected failed `/ws` retries (1 → 2 → 4 → 8 s backoff).

**Automated:** `npm run build` exit 0; `npx vitest run` 6 files, 48 tests pass.
