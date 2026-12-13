# 3D Song Galaxy — Design Spec

Date: 2026-12-13
Status: Draft for approval
Supersedes: the visual direction and frontend sections of `2026-12-12-2d-taste-atlas-design.md` (§1 visual non-goals, §2, and the frontend part of §3).

**Scope: frontend only.** [user] A separate backend upgrade by the user is coming. This spec builds the frontend, and the deliverable is the full experience in **`/playground` on mock data**. The live `/` route is wired to the data contract in §6, which is what the frontend expects from the upcoming backend; this spec builds no backend code. The new web app **replaces** the Tkinter launcher (`app_gui.py`); the launcher's removal belongs to the backend work. [user]

Who decided what: **[user]** = said or chosen by the user; **[call]** = Claude's call, open to correction.

---

## 1. Intent

The main product is the **background engine**. It watches real Spotify listening (full plays, skips, replays, Liked Songs, a "Disliked songs" playlist) and keeps steering what plays next without the user doing anything. [user]

The frontend is a **window into that engine while it runs**. It has two jobs:
1. **Show the system off.** A sophisticated engine exists with "nothing to show for it", and a hackathon application is coming up. The frontend is what makes the work visible in a demo video, screenshots and a portfolio page. [user]
2. **Make the engine's reasoning visible:** it noticed what you did, and it changed course because of it.

The headline visual is a **dark 3D galaxy of the user's songs**. The user chose the conventional look on purpose: "Maybe I shouldn't be that novel." [user] It stands out because the galaxy is visibly driven by the live engine, not because of its styling.

## 2. Goals, non-goals, anti-goals

Goals
- A striking 3D galaxy in the first seconds of a demo.
- Every engine decision shows up in the galaxy and in plain words.
- Works fully in `/playground` on mock data with no Spotify running, since that is what the demo is recorded from.

Non-goals
- No light theme, and no 2D map as the main view.
- No AI-generated genre names for clusters.
- No cloud deployment or multi-user hosting. It stays local, as before.

Anti-goals (it fails if…)
- …it looks like an unmodified template ("AI startup" purple beams and sparkles straight from a component library).
- …the motion is decoration that means nothing. Every animated thing must reflect real engine data or state.
- …a viewer can't tell within ~10 seconds that something is choosing songs and why.

## 3. The galaxy (decided)

**Solar systems.** [user] Songs are grouped into clusters by sound. Each cluster is a solar system:
- **Star** = the song at the center of the cluster, the one most similar on average to the rest (the medoid). The system is labeled by its star song ("*Nights* — Frank Ocean"), which keeps clusters free of invented genre names while still being recognizable. [user idea; labeling is a call]
- **Planets** = the other songs in the cluster, orbiting the star.
- **Orbit radius** = how far that song sounds from the star song (cosine distance between full embeddings, scaled). Orbits rotate, but a planet's radius never changes, so the motion is honest. [user idea; data mapping is a call]

Additions [call, the user accepted these as described]:
- **Comets** = bridge songs that sit between two clusters. They travel slowly back and forth between their two systems.
- **Asteroid belt** = past a per-system planet limit (start at ~40), the farther songs render as a dim particle belt instead of individual planets. This keeps large libraries readable and fast.
- **Deep background** = a faint starfield for depth. It is decorative, so it stays very subtle.

**Engine moments, animated in the galaxy:**
| Engine event | What the viewer sees |
|---|---|
| Considering candidates | The 5 candidate planets glow and pulse |
| Decision made | A line shoots from the current song to the chosen planet; the camera eases toward it |
| Now playing | The current planet is clearly lit and slightly enlarged |
| Play history | A fading trail hops planet to planet, and between systems |
| Skip (wrong mood) | A short push ripple away from that planet's system |
| Replay / Like | A pull ripple toward that planet's system |
| Disliked-playlist add | A sharp, heavier "reject" pulse; the planet dims permanently (blacklisted) |
| Wildcard pick | The chosen planet gets a distinct marker, so exploring is visibly different from exploiting |

## 4. Screen layout

Full-screen galaxy, with thin overlays on top. The galaxy stays the hero. [call]

```
┌──────────────────────────────────────────────────────────────┐
│ ● LIVE  Nights — Frank Ocean  ▬▬▬▬▬▬▭▭ 2:14        [ENGINE ⚙] │
│                                                    ┌────────┐│
│              ·  ✦ Nights system                    │ NEXT   ││
│        ·   ○    ·     ○                            │ 5 cands││
│     ○    ( ★ )    ○          ✦ Archangel system    │ scores ││
│        ·   ○  ·            ○   ( ★ )  ○            │ WILD   ││
│                    ☄ comet       ○                 └────────┘│
│ ┌──────────────────────────────────┐                         │
│ │ DECISION LOG                     │                         │
│ │ 21:14 Nights  played full → more │                         │
│ │ 21:10 Holocene skip 0:08 → less  │                         │
│ └──────────────────────────────────┘                         │
└──────────────────────────────────────────────────────────────┘
```

- **Top bar:** engine status (live / idle / reconnecting), now playing with progress, and a button for the engine drawer.
- **Decision log** (the most important overlay): newest at the top. Each entry is song → what you did → what the engine took from it, in plain words. Decision entries show "5 candidates checked · picked X (0.91)". New entries slide in.
- **Next-track panel:** the 5 candidates with scores (closeness, popularity, novelty), the chosen one marked, and a WILD tag on wildcard picks.
- **Engine drawer:** seed playlist, disliked playlist, Spotify credentials, start/stop, log tail. This keeps the current EngineDrawer's job and is restyled.
- **Interaction:** orbit, zoom and pan the camera. Hovering a planet shows title, artist and system. Clicking a system flies the camera to it. A "follow" toggle keeps the camera on the now-playing song; it is on by default, which suits demos.

**The route feature** is a small extra for fun [user]. It is not the main interaction. [call] The 3D replacement for drawing on a 2D map is **clicking 2–6 systems in order** to set waypoints, shown as a dotted route between stars. The backend's `POST /api/flight-path` then takes system ids instead of 2D points, and each waypoint's target vector is that system's star vector. This is simpler than the old freehand-to-vector mapping.

## 5. Visual direction (dark)

- Near-black background, not pure black. Songs carry the color: each system gets one hue, and its planets share it. Light is the main material: stars glow (bloom), planets are small and crisp, orbits are hairlines. [call]
- The user's earlier "no gradients" rule [user] still applies to UI surfaces: overlays are flat panels with hairline borders. Glow happens only inside the 3D scene.
- **Type:** one monospace face for telemetry and numbers, one clean sans for song titles. [call; final faces are left to the builder]
- Component-library effects are retuned to this palette (see §8). Nothing ships with library default colors.
- References: the user may add images under `docs/inspo/`. If they exist when building starts, they override the calls in this section.

## 6. Data contract the frontend expects (for the upcoming backend)

The frontend builds against this contract, and `mockTelemetry.ts` emits exactly this shape. The backend upgrade is expected to serve it. Today `galaxy.py` already projects to **3D** (`x, y, z`, UMAP with PCA fallback).

**Which songs are in the galaxy:** all of them. That means the seed playlist, Liked Songs and play history, merged and de-duplicated. [user]

```
GET /api/galaxy →
{
  tracks:  [{ id, title, artist, x, y, z, system_id, orbit_r, role: "star"|"planet"|"belt"|"comet",
              comet_systems?: [a, b] }],
  systems: [{ id, star_track_id, label, hue_index, x, y, z, size }],
  config:  { …unchanged summary… }
}
```

- **Clustering** runs on the full embeddings, not the 3D projection. Use k-means with automatic k clamped to 2–8 from library size, the same rule as the 2D spec. [call]
- **Star** = the medoid of each cluster. **orbit_r** = cosine distance to the star, normalized per system.
- **Comets** = tracks whose two nearest cluster centroids are nearly equidistant (ratio threshold left to the builder).
- **System position** = the star's 3D position. Planet render positions are computed in the frontend from `orbit_r` and a stable per-track angle and tilt; raw UMAP positions are not used for planets.
- Live state fields that were 2D (`magnet_2d`, `rocchio_pull_2d`, candidate `x, y`, event `x, y`) are **replaced by track and system ids**. The frontend places everything by id, so the backend never needs to project vectors into 3D.

## 7. States

- **Empty library (< 5 tracks):** an empty starfield with one line: "No songs embedded yet — start the engine." No crash.
- **Few tracks (5–20):** a single system is fine.
- **Reconnecting:** the galaxy stays and freezes its motion, the status shows reconnecting, and it re-syncs on reconnect (the existing `useAtlasSocket` backoff).
- **Engine idle:** the galaxy slowly drifts, the log shows the last session, and the top bar shows idle.
- **Low-power GPU:** the asteroid belt and bloom drop detail first (`PerformanceMonitor` / `AdaptiveDpr`); the frame rate holds.
- **Reduced motion:** no camera fly-throughs or ripples. Changes apply instantly with the same information.

## 8. Build choices

- **3D:** React Three Fiber (`@react-three/fiber@9`, React 19) + Drei: `Instances`/`Points` for planets and belt, `Line` for orbits and routes, `Trail` for history, `Html`/`Billboard` for labels, `CameraControls`, `Stars`. Bloom from `@react-three/postprocessing`. [call]
- **Overlays:** components from the catalog at `C:\projects\tools\ui-catalog\CATALOG.md`. Animated List for the log, Decrypted/Scrambled text for "thinking", Number Ticker / Count Up for scores, shadcn Sheet/Slider/Switch for the drawer. The frontend is plain CSS today, so either add Tailwind (`npx shadcn@latest init`) or use React Bits `TS-CSS` variants. [call; left to the builder]
- **Approaches considered:**
  - Raw three.js: works, but means more code for the same result.
  - Fake 3D on the existing Canvas 2D: can't reach the look.
  - Clustering in the browser: rejected, because only Python has the full embeddings, so orbit distances would not be honest.
- **Keep from the current frontend:** `useAtlasSocket.ts`, `mockTelemetry.ts` (extended for systems and comets), `types/atlas.ts` (updated per §6), the `/playground` route, and the EngineDrawer's behavior.
- **Replace:** `TasteMapCanvas.tsx`, `waterField.ts`, `geometry.ts` (2D), and the 2D styling in `tokens.css`.

## 9. Playground

`/playground` runs the full galaxy on mock data, with realistic, uneven clusters (the user rejected symmetric fake data), comets, and a large-library mode (2,000+ tracks) to test the belt. Its trigger buttons are play, skip, replay, like, dislike, wildcard pick and set route. A **demo autoplay** mode runs a scripted ~60s session (decisions, a skip, a like, a dislike, a system hop) so the hackathon video can be recorded hands-free. [call]

## 10. Verification

- Vitest: orbit placement (stable per track, radius matches `orbit_r`), mock data generator shape, and the socket reducer handling each event type.
- In the browser: every row of the §3 event table and every §7 state, checked by screenshot in `/playground`, plus a frame-rate check at 2,000 tracks.

## 11. Settled in review [call]

The behavior below is what the frontend and its mock data assume. The backend upgrade should match it, or the contract gets updated with it.

- **Wildcards:** `brain.pick_with_chaos` picks wildcards from ranks 6–15, outside the top 5, and the engine's behavior stays as it is. The receipt carries the top 5 **plus** the chosen track. When the chosen track is a wildcard, the panel shows it as an extra row tagged WILD, and the log reads "5 checked · wildcard pick X".
- **System identity:** the galaxy is recomputed only when the server starts (plus a manual "rebuild galaxy" button in the engine drawer). Systems never reshuffle mid-session, so no cluster-matching logic is needed.
- **Picked songs not yet in the galaxy:** most candidates come from YouTube Music and are new. When one is chosen, the server adds it live as a planet of the system whose star it is closest to (cosine), with `orbit_r` computed the same way, and emits a `planet_added` event. Candidates that aren't chosen only appear in the panel.
- **Id space:** the frontend keys every track on the engine's own track key, the same id `store.py` and `brain.py` already use, so live events and galaxy entries always match.

## 12. Left to the builder

Exact colors and fonts within §5. Planet limit per system, comet threshold, and orbit speed. Whether to add Tailwind or use CSS variants. Component structure and file layout. Camera easing values.
