# Recommendation Redo: New-Song Pool, Old/New Blend, Discord Remote — Design

Date: 2026-12-13
Status: draft, awaiting approval
Scope: how the engine finds and picks new songs, how it mixes in songs you
already have, and a Discord bot to steer it from your phone anywhere.

## Why

Today every candidate comes from YouTube Music's "up next" radio for the
last 3 seeds (`candidates.py`). The custom ranking can only reorder what
YouTube already decided is next, so there's no reason to use the engine
over YouTube or Smart Shuffle, and real genre pivots can't happen. The
"chaos" pick (`brain.pick_with_chaos`) just takes a lower-ranked YouTube
neighbor, which isn't a pivot.

**Success:** when the seed playlist plays, the new songs the engine slips
in are better than Smart Shuffle's: finds you wouldn't hit yourself, and
now and then a bold jump that still makes sense. It has to be good enough
to give you a reason to try it.

## Goals

- A standing pool of about **20 candidates**, drawn from several sources at
  different distances from what's playing, all **prepared ahead of time**:
  checked as new to you, matched to Spotify, and their sound features
  cached. When a track changes, the pick is instant and fully scored.
- A **reach** setting that decides how often a pick comes from farther out.
  That's where genre pivots come from.
- Receipts say which band and source a pick came from
  ("far jump via tag *shoegaze*").
- A **blend** setting that mixes songs you already have back in.
- Steering from your phone, at home or away, through a **Discord bot**.

## Non-goals (this round)

- A custom phone app or web page for control (Discord is the remote).
- Building our own big catalog of analyzed songs (approach B, below).
- Changing the taste magnet math, reward grading or the galaxy.

## Anti-goals (a failure even if it technically works)

- A "new" pick that turns out to be a song you already have, or old songs
  coming back so often it feels like your own playlist on loop.
- Pivots that feel like random noise rather than a jump that makes sense.
- Making the queue wait on network or embedding work.
- Running up Modal GPU cost by analyzing large batches every track.

## Approaches considered

- **A. Wide pool + reach setting** *(picked)*. Near, mid and far sources feed
  one pool that's ranked by the existing reranker; the reach setting picks
  the band. Reuses what's built; Last.fm and Deezer are free.
- **B. Our own map of music.** Pre-analyze thousands of songs and pick by
  sound distance. Most custom, but slow to build and costly before you hear
  anything. Could layer on top of A later.
- **C. Spotify's recommendations.** Ruled out: Spotify removed its
  recommendation and related-artists endpoints for new apps in late 2024.

You picked A, with a ~20-candidate cached pool so it beats plain "up next".

## Design

### Sources, by band

| Band | Source (Last.fm key present) | Fallback (no key) |
|------|------------------------------|-------------------|
| **Near** | YouTube Music watch playlist for the current/last-liked track (today's source) | same |
| **Mid** | Last.fm `artist.getSimilar` 1–2 hops out, then `artist.getTopTracks` | Deezer `/artist/{id}/related`, then `/artist/{id}/top` |
| **Far** | Last.fm tags *adjacent* to the current artist's tags (tags of similar artists the current artist doesn't carry), then `tag.getTopTracks` | Deezer genre of a related artist, then `/chart/{genre_id}/tracks` |

- Last.fm key comes from `LASTFM_API_KEY` (already read by
  `extractors/tiktok_canary.py`). It's free; you'd need to create one.
- Every source call is bounded (timeout, small limits) and never raises;
  a failing source just leaves its band thinner.

### The pool

- Target size 20. Default band split: **10 near / 6 mid / 4 far**.
- An entry is only admitted after: not known (same `is_known` rule as now:
  library, Liked Songs, play history, `song_key` matching), matched to a
  Spotify track that is also not known, and its features fetched through the
  existing `extract_fn` / `_get_cached_features` path (cached in
  `store.track_features`).
- One song per artist in the pool, and no artist from the last ~10 plays.
- Filled by a **background worker**, never on the queue path. It refills
  after each pick and on each track change.
- **Staleness:** near entries are tied to the track they came from and get
  dropped when the session moves on two tracks without using them. Mid and
  far entries live until used or 24 h old.
- Persisted in a new `pool` table in `store.db`, so a restart starts warm.

### Picking

1. Roll the band using the reach setting (below).
2. Within that band, rank with the existing reranker (`rank_and_pick` signals).
   For **far** picks, taste-cosine is down-weighted and DSP flow (BPM/key
   smoothness) is up-weighted, so the jump changes genre but the
   transition still lands.
3. If the band is empty, fall to the next-nearer band; if the whole pool is
   empty, fall back to today's live YouTube path so the queue never starves.
4. `brain.pick_with_chaos` is replaced by this band roll.

### Reach setting

One number 0–1 in `config.yaml` under `discovery.reach`; default **0.3**.
It maps to pick odds roughly: near `1 - reach`, mid `0.65·reach`,
far `0.35·reach` (0.3 → about 70% / 20% / 10%). The band split of the pool
itself stays fixed so there's always something to pick from.

### Config

```yaml
discovery:
  pool_size: 20
  reach: 0.3
  sources: {ytmusic: true, lastfm: true, deezer: true}
```

### Receipts

`reason` gains `band` and `via` (seed track, similar artist, or tag/genre).
The playlist description and galaxy decision log show it,
e.g. "Far jump via tag shoegaze — BPM match 0.9."

## Old/new blend

The rule from `1121c02` ("never queue a song you have") becomes a setting.

- **Old songs** come from Liked Songs and the seed playlist (already
  fetched by `main.known_songs`).
- The pool holds about **8 old entries** next to the 20 new ones, prepared
  the same way (features cached, Spotify URI known — no matching needed).
- Which old songs: ranked by fit to the current taste vector, boosted by
  how long since you last heard it (from `store.db` plays), so it leans
  toward songs you'd half-forgotten rather than your top few on repeat.
  Anything played in the last 3 days, or already played this session, is
  excluded.
- **New** picks keep the strict rule: never a song you have.
- Picking: first roll old vs new with `discovery.blend` (chance a pick is
  old, default **0.33**, about 1 in 3), then for new picks roll the band
  with reach as above. If the rolled side is empty, use the other side.
- Receipt: "Old favorite — last heard 5 weeks ago, fits the current vibe 0.82."

## Discord remote

A Discord *webhook* can only post, it can't hear back, so the remote is a
small **Discord bot** (`discord.py`) running inside the engine process. It
connects out to Discord, so nothing on your computer is opened to the
internet, and it works anywhere your phone has Discord.

- **Setup (you, once):** create an app in the Discord developer portal, make a
  bot, invite it to a server of yours, and put `DISCORD_BOT_TOKEN`,
  `DISCORD_CHANNEL_ID` and `DISCORD_OWNER_ID` in `.env`.
  The setup step in `app_gui.py` / `setup_modal.py` asks for them.
- **Only you:** it ignores every user but `DISCORD_OWNER_ID`.
- **Each pick** posts one message: song, artist, old or new (and band), and
  the receipt, with buttons:
  - **More like this** — counts as a strong like (same as a replay).
  - **Not this** — counts as an instant skip; if it's playing now, it skips.
  - **Wilder / Calmer** — reach ±0.1.
  - **More old / More new** — blend ±0.1.
- **`/status`** — now playing, reach, blend, pool size by band.
- **`/pause` / `/resume`** — stop or restart queuing without killing the
  engine.
- Settings changed from Discord persist in a `settings` table in `store.db`;
  `config.yaml` values are only the starting defaults.
- If the token is missing or Discord is down, the engine runs as usual.

## Where it lands in the code

- New `discovery/` (or `sources.py` + `pool.py`): source adapters, pool
  fill worker, band roll.
- `pipeline.queue_next`: takes from the pool instead of calling `cand_fn`
  live; keeps the existing Spotify-match and `add_to_queue` steps (entries
  are already matched).
- `store.py`: `pool` table.
- `main.run` / `daemon`: start the fill worker next to the poll loop.
- `candidates.py` becomes the near-band adapter.
- New `remote_discord.py`: the bot, started by `main.run` when a token is set.
- `store.py`: `settings` table (reach, blend, paused).

## Calls I made (check these)

- Default split 10/6/4 and reach 0.3.
- Deezer as the no-key fallback for mid and far.
- Far picks favor smooth BPM/key transitions over taste similarity.
- Near entries go stale after two unused tracks; mid/far after 24 h.
- The pool persists across restarts.
- Old songs lean toward ones you haven't heard in a while; blend 0.33; 8
  old entries in the pool; nothing old repeats within 3 days.
- Discord bot over Telegram or a phone page, since you're already on Discord
  and want it away from home; the buttons and commands listed above.

## Left to the builder

Exact API limits per call, tag-adjacency scoring details, worker threading
model, and the test layout (follow `tests/` conventions; all network
injectable, like `pipeline.py` today).
