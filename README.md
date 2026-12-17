<div align="center">

# SMARTER SHUFFLE

**A headless Spotify queue hijacker, standing multi-band discovery pool, and audio-forensics engine paired with a live 3D Song Galaxy.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-0b0d14?style=flat-square&labelColor=111520&color=5ea2ff)](requirements.txt)
[![React 19 + R3F](https://img.shields.io/badge/Frontend-3D%20Song%20Galaxy%20(R3F%20%2B%20Bloom)-0b0d14?style=flat-square&labelColor=111520&color=4de5c7)](frontend/package.json)
[![Audio Embeddings](https://img.shields.io/badge/Embeddings-MuQ--MuLan%20%7C%20CLAP-0b0d14?style=flat-square&labelColor=111520&color=6ae6f7)](shuffle/audio/extractors/mulan.py)
[![Serverless](https://img.shields.io/badge/Cloud-Modal%20T4%20GPU-0b0d14?style=flat-square&labelColor=111520&color=ffb963)](shuffle/cloud/modal_app.py)
[![Discord Remote](https://img.shields.io/badge/Remote-Discord%20Phone%20Bot-0b0d14?style=flat-square&labelColor=111520&color=7cb4ff)](shuffle/remote/discord_bot.py)

[Quickstart](#quickstart) · [Why Smarter Shuffle](#why-smarter-shuffle) · [3D Song Galaxy](#3d-song-galaxy) · [Architecture](#system-architecture) · [Audio Forensics](#audio-forensics--self-healing-reranker)

<br/>

<img src="docs/media/galaxy-demo.gif" alt="Smarter Shuffle 3D Song Galaxy interactive playground demo showing solar systems, comets, Decision Log, Next Pick scores, and 3D camera orbit" width="900" />

<br/>
<sub><i>Interactive <code>/playground</code> 3D Song Galaxy: solar-system vibe clusters, live Decision Log, Next Pick candidate scoring, Wildcard picks, and 3D orbit controls.</i></sub>

</div>

---

## Quickstart

**Requirements**

| Need | Why | Required? |
| :--- | :--- | :---: |
| [Python 3.11+](https://www.python.org/downloads/) | Runs the engine, terminal setup and galaxy server | Yes |
| A Spotify Premium account | Smarter Shuffle queues songs on your active playback, which Spotify limits to Premium | Yes |
| [Node.js](https://nodejs.org) | Builds the 3D galaxy (the setup page does it for you) | Only for the galaxy |
| A [Modal](https://modal.com) account | 24/7 cloud mode | Optional |

**1. Get the code**

```bash
git clone https://github.com/notnotnotnoone/smarter-shuffle.git
cd smarter-shuffle
```

**2. Start it**

| Windows | Mac / Linux |
| :--- | :--- |
| Double-click **`Start.bat`** | `python3 start.py` |

The first run creates a private `.venv` folder, installs everything into it, and opens a terminal **pre-flight** checklist. Nothing is installed system-wide. Prefer a browser? Run `python start.py --web` (or `python start.py web`) to use the setup page at <http://127.0.0.1:27182> instead — both drive the same setup.

**3. Follow the pre-flight checklist** (about three minutes)

1. **Connect Spotify.** Create a free app in the [Spotify dashboard](https://developer.spotify.com/dashboard) while signed in with a Premium account (the free Personal tier is enough). Paste the Redirect URI the checklist copies for you (`http://127.0.0.1:27182/callback` — use `127.0.0.1`, Spotify rejects `localhost`), tick **Web API**, and **Save**. Then copy the app's **Client ID** from Settings; paste it into the checklist (copying it puts it straight into the field). No Client Secret is needed.
2. **Sign in.** The Spotify tab finishes on its own. If your browser can't reach the local callback, paste the address-bar link back into the checklist.
3. **Pick a playlist.** Click one of yours, or pick **Build a seed from Liked Songs** to have a private seed playlist created for you.
4. **Launch.** Run on this computer, or deploy to the cloud (Modal) with one button. The launch console then waits for your first queued pick and shows it live; press `g` to open the 3D galaxy.

**4. Play something**

Start playing any song in Spotify on any device (desktop, phone, or car). Smarter Shuffle watches playback and queues the next pick on its own. Open the galaxy with `g` (or from the setup page) to watch its decisions live.

The Discord phone remote, Last.fm and building the 3D galaxy are optional extras — press `e` in the terminal UI or expand them on the setup page. Next time, `python start.py` lands straight in the launch console.

<details>
<summary><b>Commands</b></summary>

```bash
python start.py                  # terminal pre-flight on first run, then the launch console
python start.py --web            # browser setup page + galaxy at http://127.0.0.1:27182
python start.py check            # what is set up and what is left
python start.py headless         # listen without the web page
python start.py backfill --limit 50   # pre-analyze your playlist
python start.py test-discord     # send a test message
```

</details>

<details>
<summary><b>Working on the code</b></summary>

```
start.py          installs on first run, then starts the app
config.yaml       runtime (local or modal), pipeline toggles, weights
shuffle/
  engine/         watches playback, grades it, queues the next song
  music/          finds songs and matches them on Spotify
  audio/          previews, embeddings, analysis (extractors/)
  galaxy/         the 3D map of your library
  web/            local server, browser setup page and galaxy hosting
  tui/            terminal pre-flight, launch console and key bindings
  setup/          setup checks, Spotify sign-in (PKCE), cloud deploy
  cloud/          Modal
  remote/         Discord phone remote
frontend/         the 3D galaxy (React)
tests/
```

```bash
python -m pytest                            # backend tests
cd frontend && npm test && npm run build    # frontend tests and build
cd frontend && npm run dev                  # hot reload at :5173 (/playground needs no backend)
```

Settings and secrets live in `.env` (see [`.env.example`](.env.example)); the setup page writes it.

</details>

**Troubleshooting**

| Symptom | Fix |
| :--- | :--- |
| Galaxy is frozen and says it can't reach the server | Start Smarter Shuffle again. The page reconnects by itself. |
| Spotify says *INVALID_CLIENT: Invalid redirect URI* | The Redirect URI in your Spotify app must match the one on the setup page exactly. Click **Save** on Spotify's dashboard. |
| Logs say *Active premium subscription required for the owner of the app* | The Spotify account that owns your developer app needs an active Premium subscription. Subscribe that account (or create the app under a Premium account and add your listening account under **User Management**), wait a few hours, then restart. |
| Installing fails on the first run | Check your connection and start it again; it continues where it stopped. |
| Nothing gets queued | Spotify must be actively playing on a device. Press play, then check `python start.py check`. |
| Windows says Python is missing | Install Python 3.11+ and tick **Add python.exe to PATH**, then double-click `Start.bat` again. |

---

## Why Smarter Shuffle?

Standard shuffle modes trap listeners inside narrow label loops or random noise. **Smarter Shuffle** hijacks your active Spotify playback queue (`POST /me/player/queue`) while you listen from **desktop, mobile, or CarPlay**:

- **Library-Aware Filtering + `blend` Knob:** Reads your seed playlist, Liked Songs (`runner.known_songs`), and play history (`store.db`), normalizing remaster/live/edit titles (`pipeline.song_key`) so **new** picks (`near` / `mid` / `far`) skip songs in your library or history, while the `blend` knob (`0..1`) controls how often it mixes in **old favorites** from that library (`old_songs.choose_old`).
- **Standing Multi-Band Pool (`shuffle/engine/pool.py` + `picking.py`):** A background `Filler` thread keeps four bands pre-matched on Spotify and pre-analyzed off the queue path (`near` via YouTube Music, `mid` via Last.fm/Deezer 1–2 hops, `far` via neighbouring genres with `dsp_flow` tempo/key hand-offs, and `old` forgotten library tracks), steered live by `reach` and `blend`.
- **Zero-LLM Taste Magnet + Receipts (`shuffle/engine/brain.py` + `explain.py`):** Grades scrub-back replays (`+2.5`), full listens (`+1.0`), meh skips (`-0.3`), and instant skips (`-1.0`) via Rocchio vector math (`0.6·session + 0.25·longtime + 0.15·og`), writing a ≤300-char explanation straight into your seed playlist bio.
- **Phone Control via Discord (`shuffle/remote/discord_bot.py`):** Posts each queued pick to Discord with interactive buttons (`More like this`, `Not this`, `Wilder`, `Calmer`, `More old`, `More new`) plus `/status`, `/pause`, and `/resume`.
- **One Config Fuse Box, Two Runtimes (`config.yaml`):** Run on **Modal serverless** (deployed from the setup page: 1-min CPU cron + T4 GPU on demand) or **locally** (`python start.py`).

---

## 3D Song Galaxy

Built with **React 19, React Three Fiber, Drei, and Postprocessing Bloom** (`frontend/`), the 3D Song Galaxy turns your embedded library into navigable solar systems:

- **Stars** are cluster medoids (labeled by song & artist—no invented AI genre tags).
- **Planets** orbit their star at radii proportional to cosine distance; **comets** travel between two nearby systems; libraries with >40 tracks per system render outer tracks as **asteroid belts**.
- **System Routes:** Click 2–6 stars to steer the engine along a `70/30` trajectory between clusters.

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/media/galaxy-hero.png" alt="3D Song Galaxy with solar systems, comets, Decision Log, and Next Pick panel" width="100%" />
      <br/>
      <sub><b>3D Galaxy Cockpit:</b> Solar systems, glowing comets, live <code>DECISION LOG</code>, and <code>NEXT PICK</code> candidate bars.</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/media/galaxy-large-belt.png" alt="3D Song Galaxy large dataset mode with 2,000+ tracks and asteroid belts" width="100%" />
      <br/>
      <sub><b>Large-Library Asteroid Belts:</b> 2,000+ track stress mode rendering outer cluster tracks as particle belts.</sub>
    </td>
  </tr>
</table>

---

## System Architecture

<div align="center">
  <img src="docs/media/architecture-overview.png" alt="System topology showing Playback Daemon, Standing Pool, Reach and Blend Taste Magnet, Discord Remote, Modal vs Local runtimes, and 3D Song Galaxy" width="920" />
</div>

1. **Playback & Pool (`shuffle/engine/daemon.py` + `pool.py`):** `daemon.poll_loop` checks Spotify playback every `5s`, grades track transitions into SQLite (`store.db`), and queues instantly from the standing pool (`pipeline.queue_from_pool`).
2. **Reach & Blend (`shuffle/engine/picking.py` + `controls.py`):** `blend` (`0..1`) controls the share of old library favorites vs. new discoveries; `reach` (`0..1`) shifts odds across `near` (`1 - reach`), `mid` (`0.65 * reach`), and `far` (`0.35 * reach`).
3. **Local Server & Live UI (`shuffle/web/server.py`):** FastAPI + WebSocket server on `127.0.0.1:27182` streaming `playback_tick`, `reward_event`, `queue_decision`, and `planet_added` events to the 3D Song Galaxy.
4. **Serverless Modal (`shuffle/cloud/modal_app.py`):** A lightweight `0.25 CPU` cron checks Spotify every minute and wakes `run_active_poller`, which invokes `AudioExtractorWorker` (T4 GPU with memory snapshots) only for uncached tracks.

---

## Audio Forensics & Self-Healing Reranker

<div align="center">
  <img src="docs/media/audio-forensics-pipeline.png" alt="30s Preview Fallback Chain, Modular Extractor Fuse Box, Master Vector + 3D UMAP, and Self-Healing Reranker" width="920" />
</div>

Toggle any module in [`config.yaml`](config.yaml)—`brain.rerank_candidate()` automatically renormalizes weights across whichever signals are active (`w_i / sum(w_j for active)`), and far cross-genre jumps switch to `FAR_WEIGHTS` (`dsp_flow: 0.45`) for smooth BPM/key transitions:

| Module | File | Default | Role |
| :--- | :--- | :---: | :--- |
| **MuQ-MuLan-large** | [`mulan.py`](shuffle/audio/extractors/mulan.py) | `true` | Joint audio-text 512-d space; falls back to `LAION-CLAP` → deterministic stub (128-d stubs are never cached) |
| **Music Flamingo** | [`flamingo.py`](shuffle/audio/extractors/flamingo.py) | `false` | `nvidia/music-flamingo-2601-hf` critic JSON embedded via MuLan text (`75/25` Master Vector blend) |
| **HTDemucs 4-Stem** | [`demucs.py`](shuffle/audio/extractors/demucs.py) | `false` | Splits `vocals`, `drums`, `bass`, `other` stems and embeds each independently |
| **DSP (`librosa`)** | [`dsp.py`](shuffle/audio/extractors/dsp.py) | `true` | Extracts BPM (half/double-time aware), musical key, and RMS loudness dB |
| **TikTok Edit Canary** | [`tiktok_canary.py`](shuffle/audio/extractors/tiktok_canary.py) | `true` | Deezer `"slowed"` / `"sped up"` hit counts + optional Last.fm tags |
| **Custom Vibe Axes** | [`vibe_axes.py`](shuffle/audio/vibe_axes.py) | `true` | `normalize(mean(pos_vecs) - mean(neg_vecs))` directional steering vectors |


