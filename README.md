<div align="center">

# SMARTER SHUFFLE

**A headless Spotify queue hijacker and audio-forensics recommendation engine paired with an interactive Studio/0 × Teenage Engineering 2D Taste Atlas.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-12263a?style=flat-square&labelColor=f7fbfd)](requirements.txt)
[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20Canvas%202D-2e7bff?style=flat-square&labelColor=f7fbfd)](frontend/package.json)
[![Audio Embeddings](https://img.shields.io/badge/Embeddings-MuQ--MuLan%20%7C%20CLAP-18c9a8?style=flat-square&labelColor=f7fbfd)](extractors/mulan.py)
[![Serverless](https://img.shields.io/badge/Cloud-Modal%20T4%20GPU-ff9f2e?style=flat-square&labelColor=f7fbfd)](modal_app.py)
[![Zero LLM](https://img.shields.io/badge/Queue%20Loop-Zero--LLM%20Vector%20Math-0b8c74?style=flat-square&labelColor=f7fbfd)](brain.py)

[Overview](#why-smarter-shuffle) · [Live UI Demos](#live-interactive-demos) · [Architecture](#system-architecture) · [Audio Forensics](#audio-forensics--two-stage-dj) · [Human Math](#human-math-rewards--taste-magnet) · [Quickstart](#quickstart)

<br/>

<img src="docs/media/taste-atlas-demo.gif" alt="Smarter Shuffle 2D Taste Atlas interactive playground demo showing cluster inspection, +2.5 Like shockwaves, Wildcard picks, Elastic Leash stepping, and -2.5 Nuclear repulsion" width="900" />

<br/>
<sub><i>Interactive <code>/playground</code> sandbox: inspecting vibe spheres, triggering <code>+2.5 LIKE</code> teal shockwaves, <code>WILD</code> chaos locks, 70/30 Elastic Leash stepping, and <code>-2.5 NUKE</code> repulsion.</i></sub>

</div>

---

## Why Smarter Shuffle?

Standard shuffle modes trap listeners inside narrow label loops or random noise. **Smarter Shuffle** runs outside any custom music player by hijacking your active Spotify playback queue (`POST /me/player/queue`) while you listen from **desktop, mobile, or CarPlay**:

- **Real Human Culture + Real Acoustics:** Discovers candidates via YouTube Music watch playlists (`ytmusicapi`), then scores 30-second audio previews (`Deezer` → `iTunes` → local `yt-dlp`) with joint audio-text embeddings (`MuQ-MuLan-large`, falling back to `LAION-CLAP`), stem separation (`HTDemucs`), `librosa` BPM/key DSP, and TikTok edit detection.
- **Zero-LLM, Non-Blocking Queue Loop:** Pure vector math (`brain.py`) grades skips, full listens, and scrub-back replays in real time, writing a compact ≤300-character explanation straight into your seed playlist description (`explain.py`). If audio fetching fails, playback never stalls.
- **One Config Fuse Box, Two Runtimes (`config.yaml`):** Flip `runtime: local` (CUDA / Apple MPS / CPU) or `runtime: modal` (serverless 1-minute CPU watcher + on-demand T4 GPU analyzer), and toggle any extractor on or off—reranker weights auto-renormalize.

---

## Live Interactive Demos

### 1. Custom Freehand Flight-Path Steering (`70/30` Elastic Leash)

Sketch a trajectory across vibe clusters with **`DRAW PATH ✎`**, resample it into 2–12 waypoints, and watch the Taste Magnet (`◎`) blend **70% trajectory guidance** with **30% live Rocchio reaction pull** step-by-step:

<div align="center">
  <img src="docs/media/flight-path-steering.gif" alt="Drawing a freehand flight path across vibe spheres and stepping along the 70/30 Elastic Leash" width="880" />
</div>

### 2. Visual Cockpit & Hardware UI Gallery

The frontend (`frontend/`) pairs a high-DPI HTML5 Canvas 2D renderer (`TasteMapCanvas.tsx`) with tactile floating instrumentation across **228 mock tracks** (`6` Gaussian vibe clusters + `18` bridge tracks) in the standalone `/playground` route:

<div align="center">
  <img src="docs/media/atlas-hero.png" alt="2D Taste Atlas full viewport with vibe spheres, Compute Radar, Status Engine Bar, and Sim Deck" width="900" />
  <br/>
  <sub><b>2D Taste Atlas Cockpit</b> — Luminous Studio/0 grid canvas, active 6-step flight path, real-time <code>COS | YT | NOV</code> Compute Radar, and tactile Sim Deck.</sub>
</div>

<br/>

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/media/atlas-sphere-inspector.png" alt="Hovering a Vibe Sphere reveals its highlighted orbital ring and top representative tracks" width="100%" />
      <br/>
      <sub><b>Vibe Sphere Inspector:</b> Hovering any territory highlights its orbital boundary and surfaces representative cluster tracks without AI-invented genre labels.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/media/atlas-engine-drawer.png" alt="Expanded Daemon Engine drawer showing Seed Playlist, Disliked Playlist, Spotify OAuth inputs, and live log terminal" width="100%" />
      <br/>
      <sub><b>Daemon Engine Drawer:</b> Configure Seed &amp; Disliked playlists, Spotify client credentials, Start/Stop controls, and inspect the recessed deep-ink log screen.</sub>
    </td>
  </tr>
</table>

> [!NOTE]
> `/playground` (aliased to `/playgrounds`) runs completely offline with deterministic mock telemetry (`frontend/src/lib/mockTelemetry.ts`). The root `/` route (`LiveAtlasPage.tsx`) is wired for a live `/api/*` + `/ws` backend feed (`useAtlasSocket.ts`).

---

## System Architecture

<div align="center">
  <img src="docs/media/architecture-overview.png" alt="System topology showing Playback Daemon, Culture + Acoustics Brain, Queue & Playlist Receipts, Local vs Modal runtimes, and the 2D Taste Atlas" width="920" />
</div>

1. **Playback Watcher (`daemon.py`):** Polls `sp.current_playback()` every `5s`. Detects scrub-backs (`>5s` rewind → `+2.5`), track completions (`>=80%` or within `10s` of the end → `+1.0`), meh skips (`15–60s` → `-0.3`), and instant skips (`0–15s` → `-1.0`), persisting every play into SQLite (`store.db`).
2. **Candidate Discovery (`candidates.py` + `pipeline.py`):** Seeds `ytmusicapi.get_watch_playlist` with your active track + OG playlist anchors (up to 3 seeds × 20 tracks, deduped to 50), scores them against your live Taste Magnet, and resolves the winner to a Spotify URI (`spotify_map.py`).
3. **In-Spotify Receipts (`explain.py`):** Writes a rate-limited (max once per 60s), zero-LLM receipt into the seed playlist's bio (`PUT /playlists/{id}`) so you can see *why* a track was queued right inside the Spotify app.
4. **Local or Serverless Modal (`config.yaml` + `modal_app.py`):** Run locally on laptop/desktop hardware (`CUDA` / `MPS` / `CPU`) or deploy to Modal where a `1-min` CPU cron wakes an active poller and spins up a `T4` GPU worker (`4-bit NF4`) only when an uncached track needs analysis.

---

## Audio Forensics & Two-Stage DJ

<div align="center">
  <img src="docs/media/audio-forensics-pipeline.png" alt="30s Preview Fallback Chain, Modular Extractor Fuse Box, 75/25 Master Vector + UMAP, and Self-Healing Two-Stage DJ Reranker" width="920" />
</div>

### Extractor Fuse Box (`config.yaml`)

Toggle modules independently in [`config.yaml`](config.yaml)—`brain.rerank_candidates()` automatically renormalizes active weights via $w_i / \sum_{j \in \text{enabled}} w_j$ whenever extractors are turned off or missing:

| Module | File | Default | Role & Hardware Footprint |
| :--- | :--- | :---: | :--- |
| **MuQ-MuLan-large** | [`extractors/mulan.py`](extractors/mulan.py) | `true` | Joint audio-text 512-d space; falls back to `laion/clap-htsat-unfused` → deterministic MD5 hash stub |
| **Music Flamingo** | [`extractors/flamingo.py`](extractors/flamingo.py) | `false` | `nvidia/music-flamingo-2601-hf` critic JSON (genre, era, vocal style, edit score `1–10`) in 4-bit CUDA (~6 GB VRAM) / fp16 MPS |
| **HTDemucs 4-Stem** | [`extractors/demucs.py`](extractors/demucs.py) | `false` | Separates `drums`, `bass`, `other`, `vocals` stems and embeds each stem independently |
| **DSP (`librosa`)** | [`extractors/dsp.py`](extractors/dsp.py) | `true` | Extracts BPM (with half-time / double-time flow matching), musical key, and RMS loudness dB (0 MB VRAM) |
| **TikTok Edit Canary** | [`extractors/tiktok_canary.py`](extractors/tiktok_canary.py) | `true` | Queries Deezer `"slowed"` / `"sped up"` variant counts + optional Last.fm tags → `canary_score` |
| **Custom Vibe Axes** | [`vibe_axes.py`](vibe_axes.py) | `true` | Computes `normalize(mean(pos_vecs) - mean(neg_vecs))` directional steering vectors in SQLite |

Audio previews follow a datacenter-safe chain in [`audio_fetcher.py`](audio_fetcher.py): **Deezer 30s MP3** → **iTunes Search 30s M4A** → **local-only `yt-dlp` 32K Opus** (hard-disabled whenever `runtime == "modal"`). Master Vectors blend `0.75 * audio_vec + 0.25 * text_vec` (`galaxy.py`) and persist a fitted 3D `UMAP` model (`umap_model.pkl`) so newly analyzed tracks project into `galaxy.json` without scrambling existing coordinates.

---

## Human Math: Rewards & Taste Magnet

<div align="center">
  <img src="docs/media/reward-magnet-math.png" alt="Reward Spectrum (+2.5 Replay to -2.5 Nuke), Rocchio Session Formula, 3-Anchor Magnet Vector, Candidate Scoring, and 70/30 Elastic Leash" width="920" />
</div>

- **Session Rocchio Vector:** Uses your last 5 liked tracks (`reward >= 1.0`) vs. disliked tracks (`reward < 0`): `0.6 * pos_avg - 0.3 * neg_avg`.
- **3-Anchor Taste Magnet:** `0.60 * session + 0.25 * longtime + 0.15 * og_seed` keeps your queue reactive to right now while anchored to your overall taste and playlist identity.
- **20% Chaos Wildcards:** `pick_with_chaos()` picks rank `#1` 80% of the time and samples a wildcard from ranks `6–15` 20% of the time so discovery never stagnates.

---

## Quickstart

### 1. Backend Setup (Local Spotify Daemon)

```bash
pip install -r requirements.txt
```

Create a `.env` file (or export environment variables) with your Spotify Developer app credentials:

```env
SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
SEED_PLAYLIST_ID=your_seed_playlist_id
# Optional: enables Last.fm tags in TikTok Edit Canary
LASTFM_API_KEY=your_lastfm_key
```

Verify credentials and run the live Spotify queue hijacker:

```bash
python scripts/check_auth.py
python main.py <seed_playlist_id>
```

### 2. Backfill Your Library & Build 3D `galaxy.json`

Embed your Spotify Liked Songs (or any playlist / JSON file), store vectors in `store.db`, fit `umap_model.pkl`, and export `galaxy.json`:

```bash
# Backfill top 50 Liked Songs
python scripts/backfill.py --limit 50

# Backfill a specific playlist or local JSON list [{track_id, title, artist}]
python scripts/backfill.py --playlist <playlist_id> --limit 100
python scripts/backfill.py --input-json tracks.json --force
```

### 3. Deploy Serverless to Modal (Optional)

Create a Modal secret named `spotify-algo-secrets` containing your Spotify env vars, set `runtime: modal` in [`config.yaml`](config.yaml) (or `SPOTIFY_ALGO_RUNTIME=modal`), and deploy [`modal_app.py`](modal_app.py):

```bash
pip install modal
modal deploy modal_app.py
```

### 4. Launch the 2D Taste Atlas `/playground`

```bash
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173/playground`** to explore clusters, sketch freehand flight paths, and test reward shockwaves interactively without needing Spotify active.

---

## Repository Map & Tests

<details>
<summary><b>Click to expand module map & test commands</b></summary>

| Path | Responsibility |
| :--- | :--- |
| [`main.py`](main.py) | Spotify OAuth client builder & live daemon entrypoint |
| [`daemon.py`](daemon.py) | 5s playback polling, skip/finish/replay grading, exponential backoff |
| [`pipeline.py`](pipeline.py) | End-to-end `build_taste` → `rank_and_pick` → `queue_next` orchestrator |
| [`candidates.py`](candidates.py) | `ytmusicapi` watch-playlist candidate discovery & deduping |
| [`embed.py`](embed.py) | Fast preview embedding cache (`CLAP` / deterministic fallback) for live queuing |
| [`analyzer.py`](analyzer.py) | Full extractor orchestrator (`audio_fetcher` → `extractors` → `blend` → `store.db`) |
| [`audio_fetcher.py`](audio_fetcher.py) | 30s preview chain (`Deezer` → `iTunes` → local-only `yt-dlp`) |
| [`brain.py`](brain.py) | Rocchio magnet math, Two-Stage Retrieve/Rerank DJ, self-healing weight normalizer |
| [`galaxy.py`](galaxy.py) | `75/25` Master Vector blending, persistent 3D `UMAP` / `PCA` → `galaxy.json` |
| [`vibe_axes.py`](vibe_axes.py) | Custom positive/negative centroid difference steering axes |
| [`store.py`](store.py) | SQLite persistence for `plays`, `tracks` features, and `vibe_axes` |
| [`explain.py`](explain.py) | Zero-LLM ranking receipts & ≤300-char playlist bio formatter |
| [`spotify_map.py`](spotify_map.py) | YouTube title/artist → Spotify track URI mapper |
| [`config.py`](config.py) / [`config.yaml`](config.yaml) | Two-axis `runtime` × `pipeline` configuration loader |
| [`device_loader.py`](device_loader.py) | `CUDA` / `MPS` / `CPU` detection & 4-bit `BitsAndBytesConfig` |
| [`modal_app.py`](modal_app.py) | Modal CPU `watcher_cron`, `active_session_poller`, and `T4` GPU analyzer |
| [`extractors/`](extractors/__init__.py) | `MulanExtractor`, `FlamingoExtractor`, `DemucsExtractor`, `DspExtractor`, `TiktokCanaryExtractor` |
| [`scripts/backfill.py`](scripts/backfill.py) | Batch library analysis + `umap_model.pkl` / `galaxy.json` generator |
| [`frontend/`](frontend/src/App.tsx) | React 19 + TypeScript + Vite Studio/0 × TE 2D Taste Atlas & `/playground` |

Run backend and frontend unit tests:

```bash
# Backend unit tests
pytest -v

# Frontend geometry unit tests & production build
cd frontend && npm test && npm run build
```

</details>
