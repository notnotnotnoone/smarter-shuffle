# Spotify Hijacker v0.1 — Design (human-readable)

Date: 2026-12-12
Status: approved in brainstorm

## Win condition
Both, decoupled. Headless brain ships FIRST, 3D galaxy reads a dumb JSON later.
No galaxy code until daemon is queuing bangers.

## How you use it
Seed playlist `🤖 AI Queue` in normal Spotify.
Daemon polls `/me/player/currently-playing` every 5s. When seed is playing,
it injects into `/me/player/queue`. No custom UI. Works with lock-screen / CarPlay.

## Candidate pool (culture)
`ytmusicapi` only for v0.1. Pull 50-100 related/radio tracks from last 3 likes,
map back to Spotify IDs via search. Guarantees real human songs, no stock audio.

## Brain (acoustics)
Frozen pretrained `MuQ-MuLan-large` (fallback `LAION-CLAP`). Text+audio in same space,
so `2am rain drive` queries work. MERT deferred.

Audio source chain:
1. cached vector -> instant
2. Deezer 30s preview (~300ms) -> embed, cache, throw away MP3
3. yt-dlp potato-clip (`worstaudio, 00:00-00:30, opus 32K`, ~1-2s) in background worker only
4. if all fail -> queue dumb ytmusic candidate anyway, backfill later

Never block the queue on embedding.

## Taste magnet (human math)
Taste = magnet pulled by 3 things:
- 60% right now (last 3-5 songs, Rocchio blend)
- 25% all-time you (long-term centroid)
- 15% OG playlist (seed playlist centroid, light home-base gravity)

Rewards:
- skip 0-15s = -1.0 (instant ick, punch magnet away)
- skip 15-60s = -0.3 (meh)
- listen 80%+ = +1.0
- rewind / replay / like = +2.5 (teleport toward)

Rocchio update: `session = 0.6*pos_avg - 0.3*neg_avg`, blended with long-term + OG.

## Ranking
For each of 50 candidates:
`score = 0.6*cosine(candidate, session_vec) + 0.3*yt_rank + 0.1*novelty`
Then epsilon-greedy: 80% top scores, 20% wildcard outside cluster.

## Proof it's fire
60-sec survival rate + explicit likes.
Baseline: run Smart Shuffle 2 days, then beat it. No vibes-only copium.

## Explainability (zero-LLM, in-Spotify hack)
No LLM. Every queued track saves a receipt already computed for ranking:
`reason: {top_pos_track, yt_source_track, scores, wildcard_bool}`.

Display hack: `PUT /playlists/{AI Queue}` description (300-char limit, visible
inside normal Spotify app when you open the playlist). Example:
`Last: X — replayed Y pushed me here (0.87). YT after Z.`
Full receipts stay in `store.db` + `galaxy.json` for hover tooltips in galaxy.
Optional OS toast on inject (outside Spotify, zero-friction).

## Galaxy leash
Python dumps 200 liked songs -> UMAP -> `galaxy.json` `{id, x,y,z}`.
Three.js reads that file only. Live taste-dot later.

## v0.1 files
- `daemon.py` — poll, log skips, inject queue
- `candidates.py` — ytmusic -> Spotify IDs
- `embed.py` — Deezer / potato-dlp -> vector -> sqlite-vec
- `brain.py` — magnet math + ranking + chaos
- `store.db` — plays: track_id, skipped_at_ms, reward
- `galaxy.json` — brain <-> galaxy contract
- `galaxy/` — static viewer only
