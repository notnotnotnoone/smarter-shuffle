# 2D Taste Atlas & Flight-Path Steering — Design Spec

Date: 2026-12-12
Status: Approved in brainstorming

## 1. Goal & Scope

Replace the legacy Tkinter launcher (`app_gui.py`) with a local, Teenage Engineering × ASCII-styled **2D Taste Atlas** web application served by Python (`server.py`). The app visualizes the user's embedded Spotify library as abstract vibe-spheres on a 2D map, lets the user sketch a 2D flight path to steer Spotify's queue via an Elastic Leash, surfaces live semi-technical brain telemetry, and includes a standalone `/playgrounds` route to demo and tune every visual component without needing Spotify active.

**Explicit non-goals:**
- No cloud/Vercel deployment or multi-user OAuth SaaS backend.
- No 3D WebGL/Three.js scene (2D HTML5 Canvas provides crisp non-dark-mode parity, freehand spline drawing, and legible telemetry).
- No LLM-generated genre labels for spheres (spheres stay abstract; hovering reveals representative tracks).

---

## 2. Visual Direction: Teenage Engineering × Subtle ASCII

- **Palette (Non-Dark-Mode):**
  - Canvas surface: matte warm chalk (`#F4F3EE`) with subtle dot-matrix coordinate grid (`#D8D6CE`).
  - Ink & borders: crisp charcoal-black (`#141413`), secondary ink (`#6B6962`), hairline 1px borders (`#D0CEC5`).
  - Primary signal accent: Teenage Engineering signal orange (`#FF5500`) for active flight path, live taste magnet, and primary actions.
  - Telemetry accents: muted teal (`#0D9488`) for positive `+2.5` Like/Replay pulls; vermilion (`#DC2626`) for `-2.5` Nuclear Dislike shockwaves.
  - Zero glossy/rainbow gradients. Abstract vibe-spheres use flat low-opacity neutral/pastel washes with thin dashed orbital rims.
- **Typography & Micro-Language:**
  - Monospace primary font (`JetBrains Mono` / `IBM Plex Mono` / system mono fallback) for telemetry, coordinates, tags, and controls.
  - Subtle ASCII instrumentation for HUD readouts and markers: `[● LIVE]`, `[○ IDLE]`, `[COS 0.87]`, `[STEP 02/06 ──► LEASH 70/30]`, `[██████░░░░ 01:42]`, crosshair (`+`), track (`×`), magnet (`◎`).

---

## 3. System Architecture & Module Boundaries

One local Python entrypoint (`server.py`, FastAPI + `uvicorn`) runs on `0.0.0.0:8787` (accessible on desktop and phone over LAN), serves the built React/Vite bundle (`frontend/dist/`), and manages the background daemon thread.

### Backend (`server.py` + targeted upgrades)

1. **`server.py` (new FastAPI + WebSocket server):**
   - `GET /api/galaxy` — Returns 2D projected track nodes (`{id, title, artist, x, y, sphere_id}`), abstract vibe-spheres (`{id, cx, cy, radius, track_count, top_tracks}`), and current engine config summary (without exposing raw secrets).
   - `GET /api/state` — Returns current snapshot (engine run state, now-playing track + progress, magnet 2D position, active flight path + step index, last telemetry receipt, recent graded events).
   - `POST /api/config` — Saves `seed_playlist`, `disliked_playlist`, `client_id`, `client_secret`, and `redirect_uri` to `spotify-algo-config.json`.
   - `POST /api/engine/start` & `POST /api/engine/stop` — Starts/stops `daemon.poll_loop` in a background thread via `threading.Event`.
   - `POST /api/flight-path` — Accepts `{points: [{x, y}, ...], steps: int}` (2–12 steps, default 6). Samples `steps` evenly spaced 2D waypoints, maps each waypoint to a real high-D target vector, activates the flight path, and broadcasts the updated state.
   - `DELETE /api/flight-path` — Clears the active flight path and returns the brain to pure live Rocchio mode.
   - `WS /ws` — Pushes JSON event envelopes (`state_snapshot`, `playback_tick`, `reward_event`, `queue_decision`, `log_line`) to all connected clients.

2. **`galaxy.py` (upgraded to 2D + Vibe-Spheres + Live Vector Projection):**
   - Projects cached high-D track vectors to normalized 2D `(x, y)` in `[-1, 1]` using UMAP (`n_components=2`), falling back to 2D PCA, then deterministic seeded positions.
   - Clusters high-D embeddings into abstract vibe-spheres (k-means / density clustering with automatic `k` clamped to `2..8` based on library size) and computes each sphere's 2D center `(cx, cy)`, enclosing radius, high-D centroid vector, and up to 5 representative `top_tracks`.
   - Provides two pure helper functions:
     - `project_vector_2d(vec, tracks)` — Maps any live high-D vector (magnet, candidate) onto the existing 2D map via top-k cosine-weighted averaging of known 2D track positions (stable, no UMAP refit jitter).
     - `waypoint_2d_to_vector(x, y, spheres, tracks)` — Maps a 2D flight-path waypoint to a real high-D target vector via inverse-distance-weighted blending of the nearest sphere centroids and tracks (never inverting empty UMAP void).

3. **`brain.py` (Elastic Leash + Full Telemetry Receipts):**
   - Extends magnet computation with optional `path_target_vec`:
     - When a flight path is active: `effective_magnet = normalize(0.70 * path_target_vec + 0.30 * live_rocchio_vec)`.
     - When no flight path is active: existing pure Rocchio blend (`0.60 * session + 0.25 * long_term + 0.15 * og`).
   - Returns structured telemetry receipts on every queue decision:
     - `chosen`: `{id, title, artist, score, cosine, yt_rank, novelty, wildcard}`
     - `candidates`: top 5 ranked candidates with `{id, title, artist, x, y, score, cosine, yt_rank, novelty}`
     - `magnet_2d`: `{x, y}` and `path_target_2d`: `{x, y} | null`
     - `reason_text`: compact zero-LLM explanation string.

4. **`daemon.py`, `main.py`, & `store.py` (Phone Like/Dislike + Event Callbacks):**
   - Add `user-library-read` and `playlist-read-private` to `SCOPE` in `main.py`.
   - **Phone Like (`+2.5`):** On track start, record whether the track is in the user's Liked Songs (`current_user_saved_tracks_contains`). If it transitions `False -> True` during playback, log a `+2.5` Like reward immediately and emit a `reward_event`.
   - **Phone Skip (`-1.0` / `-0.3`):** Existing skip grading (`<=15s = -1.0`, `15–60s = -0.3`). Temporary session push only — never blacklisted.
   - **Phone Nuclear Dislike (`-2.5` + Permanent Blacklist):** When `disliked_playlist` is configured, poll its track IDs every 30s (and on track change). Any newly added track is persisted in a `blacklist` table in `store.db`, logged with reward `-2.5`, excluded from all future candidate pools, and emits a `reward_event` (triggering a vermilion shockwave on the 2D map).
   - **Flight-Path Advancement (Elastic Leash):** After each queued track resolves (finish or skip), advance the active flight-path step (`step_idx += 1`); when `step_idx >= steps`, clear the flight path cleanly and return to natural drift.
   - Emit thread-safe callbacks to `server.py` for WebSocket fan-out.

### Frontend (`frontend/` — React + TypeScript + Vite + HTML5 Canvas 2D)

- **Routes:**
  - `/` — Live 2D Taste Atlas connected to `/api/*` and `/ws`.
  - `/playgrounds` — Standalone interactive visual sandbox using a deterministic mock data engine (`mockTelemetry.ts`) with one-click triggers (`[SIMULATE +2.5 LIKE]`, `[SIMULATE -2.5 NUCLEAR]`, `[SIMULATE WILDCARD]`, `[ADVANCE FLIGHT STEP]`) and live component showcase.
- **Core Components (each single-responsibility):**
  - `TasteMapCanvas.tsx` — High-DPI `<canvas>` renderer with pan/zoom, dot-matrix grid, abstract vibe-spheres, track markers (`×`), hover highlights, freehand Bezier flight-path drawing, animated taste magnet (`◎`), Elastic Leash vector arrows, candidate radar pings (`+`), and `+2.5`/`-2.5` pulse rings.
  - `StatusEngineBar.tsx` — Top-left status pill (`[● LIVE]` / `[○ IDLE]`), now-playing readout with ASCII progress bar, and toggle for `EngineDrawer.tsx` (Seed Playlist, Disliked Songs Playlist, Spotify credentials, Start/Stop, live log tail).
  - `FlightPathControls.tsx` — Bottom-left `[DRAW PATH]` / `[CLEAR]` controls, step stepper (`2–12`), and Elastic Leash progress indicator (`[STEP 02/06 ──► LEASH 70/30]`).
  - `TelemetryRail.tsx` — Collapsible right rail displaying Next-Track Candidate Radar (top 5 with ASCII `COS | YT | NOV` bars + `[WILD]` tag) and Recent Signal Feed (last 5 graded events).
  - `useAtlasSocket.ts` — WebSocket hook with exponential-backoff reconnect (`[○ RECONNECTING]`) that preserves locally sketched flight paths across transient disconnects.

---

## 4. Data Flow

1. **Startup:** `python server.py` loads `spotify-algo-config.json`, initializes `store.db`, serves `frontend/dist/` on `:8787`, and opens the browser.
2. **Map Load:** Browser fetches `GET /api/galaxy` and `GET /api/state`, renders vibe-spheres and tracks, and opens `WS /ws`.
3. **Steering:** User draws a curve on `TasteMapCanvas`, adjusts `steps` (default `6`), and releases -> `POST /api/flight-path` computes `N` high-D target vectors on the backend and broadcasts the active path.
4. **Live Loop:** User plays music on desktop or phone Spotify. `daemon.py` grades listens, skips, phone Likes (`+2.5`), and Disliked-playlist additions (`-2.5` + blacklist); `brain.py` blends `70% path_target + 30% live_rocchio`, ranks candidates, queues the next track, and broadcasts `queue_decision` + `reward_event` over `/ws` -> canvas animates magnet motion, candidate radar, and force arrows in real time.

---

## 5. Error Handling & Edge Cases

- **Sparse / empty library (`< 5` embedded tracks):** `GET /api/galaxy` returns empty `spheres: []` and available `tracks`; canvas displays a centered crosshair empty state (`[NO VECTORS YET — PRESS START IN ENGINE]`) with no UMAP/clustering crash.
- **WebSocket disconnect or server restart:** `useAtlasSocket` retries with capped exponential backoff (`1s -> 2s -> 4s -> 8s`), displays `[○ RECONNECTING]`, and re-syncs `/api/state` upon reconnection without crashing the canvas.
- **Unconfigured Disliked playlist:** Nuclear dislike watcher gracefully no-ops; Like/Skip grading continues normally.
- **Spotify API rate limits / network blips:** Existing exponential backoff in `daemon.py` remains intact; errors stream into the Engine Drawer log tail without crashing `server.py`.

---

## 6. Verification & Testing

- **Backend (`pytest`):**
  - `tests/test_galaxy_2d.py`: 2D projection, sphere clustering on 0/1/5/50 tracks, `project_vector_2d`, and `waypoint_2d_to_vector` normalization.
  - `tests/test_elastic_leash.py`: 70/30 Elastic Leash blending, step progression, completion reset, and candidate telemetry receipt shape.
  - `tests/test_phone_signals.py`: `+2.5` Like transition detection, `-2.5` Disliked-playlist detection + permanent blacklist exclusion in `store.py`, and non-blacklisted `-1.0` skips.
  - `tests/test_server.py`: FastAPI `TestClient` tests for `/api/galaxy`, `/api/state`, `/api/config`, `/api/flight-path`, and `/ws` handshake.
- **Frontend (`vitest` + manual browser check):**
  - Unit tests for Bezier flight-path resampling and world↔screen canvas coordinate transforms.
  - Interactive verification of `/playgrounds` (all states, hover spheres, draw path, trigger `+2.5` / `-2.5` / wildcard animations) and `/` against the live local server.
