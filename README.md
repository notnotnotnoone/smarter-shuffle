<div align="center">

# SMARTER SHUFFLE

**A headless Spotify queue hijacker, standing multi-band discovery pool, and audio-forensics engine paired with a live 3D Song Galaxy.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-0b0d14?style=flat-square&labelColor=111520&color=5ea2ff)](requirements.txt)
[![React 19 + R3F](https://img.shields.io/badge/Frontend-3D%20Song%20Galaxy%20(R3F%20%2B%20Bloom)-0b0d14?style=flat-square&labelColor=111520&color=4de5c7)](frontend/package.json)
[![Audio Embeddings](https://img.shields.io/badge/Embeddings-MuQ--MuLan%20%7C%20CLAP-0b0d14?style=flat-square&labelColor=111520&color=6ae6f7)](extractors/mulan.py)
[![Serverless](https://img.shields.io/badge/Cloud-Modal%20T4%20GPU-0b0d14?style=flat-square&labelColor=111520&color=ffb963)](modal_app.py)
[![Discord Remote](https://img.shields.io/badge/Remote-Discord%20Phone%20Bot-0b0d14?style=flat-square&labelColor=111520&color=7cb4ff)](remote_discord.py)

[Quickstart](#quickstart) · [Why Smarter Shuffle](#why-smarter-shuffle) · [3D Song Galaxy](#3d-song-galaxy) · [Architecture](#system-architecture) · [Audio Forensics](#audio-forensics--self-healing-reranker)

<br/>

<img src="docs/media/galaxy-demo.gif" alt="Smarter Shuffle 3D Song Galaxy interactive playground demo showing solar systems, comets, Decision Log, Next Pick scores, and 3D camera orbit" width="900" />

<br/>
<sub><i>Interactive <code>/playground</code> 3D Song Galaxy: solar-system vibe clusters, live Decision Log, Next Pick candidate scoring, Wildcard picks, and 3D orbit controls.</i></sub>

</div>

---

## Quickstart

You need **Python 3.11+**, a Spotify account, and (for the 3D UI) **Node.js**. Then:

```bash
pip install -r requirements.txt
python setup_wizard.py
```

The wizard walks you through everything and **checks each step as you go**:

1. Pick **Local** (this computer) or **Modal** (24/7 in the cloud).
2. Create a Spotify app (it tells you the exact Redirect URI to paste) and verifies your keys immediately.
3. Sign in to Spotify and pick a **seed playlist** (your taste sample; right-click it > Share > Copy link).
4. *Optional:* Discord phone remote. It sends a real test message so you know it works.
5. Builds the UI and opens it.

From then on, starting it is one command:

```bash
python server.py        # opens http://127.0.0.1:8787
```

Stuck or unsure what's left? `python setup_wizard.py --check` shows a checklist, and `python setup_wizard.py --test-discord` re-tests the Discord remote. Safe to re-run any time.

<details>
<summary><b>Other ways to run it</b></summary>

```bash
python setup_modal.py                       # shortcut for: setup_wizard.py --mode modal
python main.py                              # headless daemon, no UI
python app_gui.py                           # small desktop launcher
python scripts/backfill.py --limit 50       # pre-analyze your library and build galaxy.json
cd frontend && npm run dev                  # hot-reload UI dev server at http://localhost:5173
                                            # (/playground works with no backend, using mock data)
```

</details>

<details>
<summary><b>Manual setup: environment variables (<code>.env</code>) &amp; tests</b></summary>

Copy [`.env.example`](.env.example) to `.env` and fill it in (the wizard does this for you):

```env
SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback   # must match your Spotify app exactly (127.0.0.1, not localhost)
SEED_PLAYLIST_ID=your_seed_playlist_id

LASTFM_API_KEY=            # optional: wider mid/far discovery
DISCORD_BOT_TOKEN=         # optional: phone remote
DISCORD_CHANNEL_ID=
DISCORD_OWNER_ID=
```

```bash
pytest -v                                   # backend tests
cd frontend && npm test && npm run build    # frontend tests + production build
```

</details>

**Troubleshooting**

| Symptom | Fix |
| :--- | :--- |
| Galaxy is frozen and says it can't reach the server | Run `python server.py` in a terminal. The page reconnects by itself. |
| `server.py` says the UI isn't built | `cd frontend && npm install && npm run build`, or just re-run `python setup_wizard.py`. |
| Spotify login says *INVALID_CLIENT: Invalid redirect URI* | The Redirect URI in your Spotify app must be exactly `http://127.0.0.1:8888/callback`. Click **Save** on the dashboard. |
| Discord test fails | The wizard says which part failed (token, channel, or permissions). |

---

## Why Smarter Shuffle?

Standard shuffle modes trap listeners inside narrow label loops or random noise. **Smarter Shuffle** hijacks your active Spotify playback queue (`POST /me/player/queue`) while you listen from **desktop, mobile, or CarPlay**:

- **Library-Aware Filtering + `blend` Knob:** Reads your seed playlist, Liked Songs (`main.known_songs`), and play history (`store.db`), normalizing remaster/live/edit titles (`pipeline.song_key`) so **new** picks (`near` / `mid` / `far`) skip songs in your library or history, while the `blend` knob (`0..1`) controls how often it mixes in **old favorites** from that library (`old_songs.choose_old`).
- **Standing Multi-Band Pool (`pool.py` + `picking.py`):** A background `Filler` thread keeps four bands pre-matched on Spotify and pre-analyzed off the queue path (`near` via YouTube Music, `mid` via Last.fm/Deezer 1–2 hops, `far` via neighbouring genres with `dsp_flow` tempo/key hand-offs, and `old` forgotten library tracks), steered live by `reach` and `blend`.
- **Zero-LLM Taste Magnet + Receipts (`brain.py` + `explain.py`):** Grades scrub-back replays (`+2.5`), full listens (`+1.0`), meh skips (`-0.3`), and instant skips (`-1.0`) via Rocchio vector math (`0.6·session + 0.25·longtime + 0.15·og`), writing a ≤300-char explanation straight into your seed playlist bio.
- **Phone Control via Discord (`remote_discord.py`):** Posts each queued pick to Discord with interactive buttons (`More like this`, `Not this`, `Wilder`, `Calmer`, `More old`, `More new`) plus `/status`, `/pause`, and `/resume`.
- **One Config Fuse Box, Two Runtimes (`config.yaml`):** Run on **Modal serverless** (`python setup_modal.py` guided setup with 1-min CPU cron + T4 GPU on demand) or **locally** (`python server.py`, `python app_gui.py`, or `python main.py`).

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

1. **Playback & Pool (`daemon.py` + `pool.py`):** `daemon.poll_loop` checks Spotify playback every `5s`, grades track transitions into SQLite (`store.db`), and queues instantly from the standing pool (`pipeline.queue_from_pool`).
2. **Reach & Blend (`picking.py` + `controls.py`):** `blend` (`0..1`) controls the share of old library favorites vs. new discoveries; `reach` (`0..1`) shifts odds across `near` (`1 - reach`), `mid` (`0.65 * reach`), and `far` (`0.35 * reach`).
3. **Local Server & Live UI (`server.py`):** FastAPI + WebSocket server on `127.0.0.1:8787` streaming `playback_tick`, `reward_event`, `queue_decision`, and `planet_added` events to the 3D Song Galaxy.
4. **Serverless Modal (`modal_app.py` + `setup_modal.py`):** A lightweight `0.25 CPU` cron checks Spotify every minute and wakes `run_active_poller`, which invokes `AudioExtractorWorker` (T4 GPU with memory snapshots) only for uncached tracks.

---

## Audio Forensics & Self-Healing Reranker

<div align="center">
  <img src="docs/media/audio-forensics-pipeline.png" alt="30s Preview Fallback Chain, Modular Extractor Fuse Box, Master Vector + 3D UMAP, and Self-Healing Reranker" width="920" />
</div>

Toggle any module in [`config.yaml`](config.yaml)—`brain.rerank_candidate()` automatically renormalizes weights across whichever signals are active (`w_i / sum(w_j for active)`), and far cross-genre jumps switch to `FAR_WEIGHTS` (`dsp_flow: 0.45`) for smooth BPM/key transitions:

| Module | File | Default | Role |
| :--- | :--- | :---: | :--- |
| **MuQ-MuLan-large** | [`extractors/mulan.py`](extractors/mulan.py) | `true` | Joint audio-text 512-d space; falls back to `LAION-CLAP` → deterministic stub (128-d stubs are never cached) |
| **Music Flamingo** | [`extractors/flamingo.py`](extractors/flamingo.py) | `false` | `nvidia/music-flamingo-2601-hf` critic JSON embedded via MuLan text (`75/25` Master Vector blend) |
| **HTDemucs 4-Stem** | [`extractors/demucs.py`](extractors/demucs.py) | `false` | Splits `vocals`, `drums`, `bass`, `other` stems and embeds each independently |
| **DSP (`librosa`)** | [`extractors/dsp.py`](extractors/dsp.py) | `true` | Extracts BPM (half/double-time aware), musical key, and RMS loudness dB |
| **TikTok Edit Canary** | [`extractors/tiktok_canary.py`](extractors/tiktok_canary.py) | `true` | Deezer `"slowed"` / `"sped up"` hit counts + optional Last.fm tags |
| **Custom Vibe Axes** | [`vibe_axes.py`](vibe_axes.py) | `true` | `normalize(mean(pos_vecs) - mean(neg_vecs))` directional steering vectors |


