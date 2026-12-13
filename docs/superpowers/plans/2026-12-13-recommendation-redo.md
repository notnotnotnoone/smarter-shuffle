# Recommendation Redo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace "rerank YouTube's up-next" with a prepared pool of new songs from near/mid/far sources plus old favorites, picked by reach and blend settings that a Discord bot can change from a phone.

**Architecture:** A background filler keeps a `pool` table in `store.db` stocked (20 new across 3 bands + 8 old), each entry already checked, Spotify-matched and feature-cached. On track change, `pipeline.queue_from_pool` rolls old/new (blend) then band (reach), ranks that slice with the existing reranker and queues instantly; the old live YouTube path is the fallback. A `Controls` object (persisted in a `settings` table) is shared by the engine and a `discord.py` bot.

**Tech Stack:** Python 3, sqlite3, requests (Last.fm + Deezer HTTP), ytmusicapi, spotipy, discord.py 2.x, pytest.

**Spec:** `docs/superpowers/specs/2026-12-13-new-song-pool-design.md`

## Global Constraints

- Never block the queue on network or embedding work: filling happens off the queue path.
- Every source/HTTP/Discord call is bounded (timeout ≤ 10 s) and never raises out of its module.
- A **new** pick is never a song you have (library, Liked Songs, play history, `pipeline.song_key` match, Spotify match).
- Old picks: never anything played in the last **3 days** or already played this session.
- Pool targets: **near 10, mid 6, far 4, old 8**. Defaults: **reach 0.3, blend 0.33**.
- Band odds from reach: near `1 - reach`, mid `0.65 * reach`, far `0.35 * reach`.
- Staleness: near entries dropped after **2** plays since they were added; mid/far/old after **24 h**.
- One entry per artist in the pool; no artist from the last **10** plays.
- Discord bot acts only for `DISCORD_OWNER_ID`; engine runs normally with no token or with Discord down.
- Reach and blend step **±0.1**, clamped to [0, 1].
- No LLM anywhere. All network injectable for tests (follow `tests/test_new_songs_only.py` style).
- `config.yaml` stays two levels deep (the fallback parser in `config.py` only reads two levels).

## Review Focus

1. **No `LASTFM_API_KEY`** → mid and far still fill from Deezer; nothing errors. (Task 3 test `test_mid_far_fall_back_to_deezer_without_key`.)
2. **Every source down / pool empty** → a song still gets queued through the old live YouTube path. (Task 6 test `test_empty_pool_falls_back_to_live_path`.)
3. **Empty or tiny library / everything heard recently** → old side is empty and the pick comes from new, even at blend 1.0. (Task 4 test `test_all_recent_gives_no_old`, Task 6 test `test_blend_one_with_no_old_picks_new`.)
4. **A Discord button pressed by someone else in the server** → ignored, no setting change. (Task 8 test `test_other_users_are_ignored`.)
5. **The same song arriving from two sources, or a song already queued** → it is in the pool once and never queued twice. (Task 5 test `test_same_song_from_two_bands_is_kept_once`, Task 6 test `test_queued_entry_leaves_pool`.)

---

### Task 1: Settings, controls and discovery config

**Files:**
- Modify: `store.py` (add `settings` table + accessors)
- Create: `controls.py`
- Modify: `config.py` (add `DiscoveryConfig`), `config.yaml` (add `discovery:` section)
- Test: `tests/test_controls.py`

**Interfaces:**
- Produces:
  - `store.get_setting(path: str, name: str) -> str | None`, `store.set_setting(path: str, name: str, value: str) -> None` (table `settings(name TEXT PRIMARY KEY, value TEXT)`, created in `init_db`).
  - `config.DiscoveryConfig(pool_size_near=10, pool_size_mid=6, pool_size_far=4, pool_size_old=8, reach=0.3, blend=0.33, use_ytmusic=True, use_lastfm=True, use_deezer=True)`; `AppConfig.discovery` field, parsed from `discovery:` with those flat keys.
  - `controls.Controls(db_path: str, defaults: DiscoveryConfig)` — thread-safe (a `threading.Lock`), properties `reach: float`, `blend: float`, `paused: bool`; methods `nudge(name: str, delta: float) -> float` (name in `"reach"|"blend"`, clamps to [0, 1], rounds to 2 dp, persists, returns new value), `set_paused(v: bool) -> None`, `veto(track_id: str) -> None`, `is_vetoed(track_id: str) -> bool`, `clear_veto(track_id: str) -> None` (vetoes are in memory only).

- [ ] **Step 1: Write the failing tests**

```python
def test_defaults_come_from_config(tmp_path):
    c = Controls(db(tmp_path), DiscoveryConfig())
    assert (c.reach, c.blend, c.paused) == (0.3, 0.33, False)

def test_nudge_clamps_and_persists(tmp_path):
    path = db(tmp_path)
    c = Controls(path, DiscoveryConfig())
    for _ in range(10):
        c.nudge("reach", 0.1)
    assert c.reach == 1.0
    assert Controls(path, DiscoveryConfig()).reach == 1.0
    assert c.nudge("blend", -1.0) == 0.0

def test_pause_persists_and_veto_is_memory_only(tmp_path):
    path = db(tmp_path)
    c = Controls(path, DiscoveryConfig()); c.set_paused(True); c.veto("t1")
    c2 = Controls(path, DiscoveryConfig())
    assert c2.paused is True and c.is_vetoed("t1") and not c2.is_vetoed("t1")

def test_discovery_section_parses(tmp_path):
    p = tmp_path / "c.yaml"; p.write_text("discovery:\n  reach: 0.5\n  use_lastfm: false\n")
    d = load_config(str(p)).discovery
    assert d.reach == 0.5 and d.use_lastfm is False and d.pool_size_far == 4
```

(`db(tmp_path)` = a helper that runs `store.init_db` on `tmp_path / "s.db"` and returns the path.)

- [ ] **Step 2: Run** `python -m pytest tests/test_controls.py -v` — Expected: FAIL (ImportError on `controls`).
- [ ] **Step 3: Implement** the store accessors, `DiscoveryConfig` + parsing in `load_config`, the `discovery:` block in `config.yaml` with the defaults above, and `controls.Controls`.
- [ ] **Step 4: Run** `python -m pytest tests/test_controls.py -v` — Expected: PASS. Then `python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** `feat(controls): persisted reach/blend/pause settings and discovery config`

---

### Task 2: Pick math (band odds, rolls, far weights)

**Files:**
- Create: `picking.py`
- Test: `tests/test_picking.py`

**Interfaces:**
- Produces:
  - `band_odds(reach: float) -> dict[str, float]` → `{"near": 1-r, "mid": 0.65*r, "far": 0.35*r}`.
  - `roll_side(blend: float, have_old: bool, have_new: bool, rng=random.random) -> str` → `"old"` if `rng() < blend`, else `"new"`; if the rolled side is empty, the other; `""` if both empty.
  - `roll_band(reach: float, available: set[str], rng=random.random) -> str | None` → roll by `band_odds`; if the rolled band is not available, step **nearer** (far → mid → near), then farther; `None` if `available` is empty.
  - `FAR_WEIGHTS: dict[str, float] = {"galaxy_proximity": 0.15, "stem_match": 0.20, "dsp_flow": 0.45, "vibe_axis": 0.10, "yt_rank": 0.0, "novelty": 0.10}`.

- [ ] **Step 1: Write the failing tests**

```python
def test_band_odds_at_default_reach():
    o = band_odds(0.3)
    assert o == pytest.approx({"near": 0.7, "mid": 0.195, "far": 0.105})

def test_roll_side_uses_blend_and_falls_back():
    assert roll_side(0.33, True, True, rng=lambda: 0.1) == "old"
    assert roll_side(0.33, True, True, rng=lambda: 0.9) == "new"
    assert roll_side(1.0, False, True, rng=lambda: 0.0) == "new"
    assert roll_side(0.5, False, False) == ""

def test_roll_band_steps_nearer_when_empty():
    assert roll_band(1.0, {"near", "mid", "far"}, rng=lambda: 0.99) == "far"
    assert roll_band(1.0, {"near", "mid"}, rng=lambda: 0.99) == "mid"
    assert roll_band(0.0, {"far"}, rng=lambda: 0.0) == "far"
    assert roll_band(0.3, set()) is None
```

- [ ] **Step 2: Run** `python -m pytest tests/test_picking.py -v` — Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** `picking.py` (roll walks cumulative odds near→mid→far).
- [ ] **Step 4: Run** `python -m pytest tests/test_picking.py -v` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(picking): band odds from reach, old/new roll from blend`

---

### Task 3: Song sources (near / mid / far)

**Files:**
- Create: `sources.py`
- Modify: `candidates.py` only if needed to expose a single-seed helper (keep `get_candidates` working)
- Test: `tests/test_sources.py`

**Interfaces:**
- Consumes: `candidates.get_candidates(seed_video_ids, limit)`.
- Produces: every function returns `list[Found]` where `Found = {"title": str, "artist": str, "band": "near"|"mid"|"far", "via": str}` and never raises.
  - `near(title: str, artist: str, limit: int = 20, yt=None) -> list[Found]` — YTMusic search for the seed → watch playlist (existing path); `via` = `"after <title>"`. `yt` injectable (object with `search` and `get_watch_playlist`).
  - `mid(artist: str, limit: int = 20, http_get=None, api_key: str | None = None) -> list[Found]` — with a key: Last.fm `artist.getsimilar` (limit 10), then for 1–2 hops (second hop from the top 3 similar) `artist.gettoptracks` (limit 3 each); `via` = `"similar to <artist>"`. Without a key: Deezer `/search/artist?q=` → `/artist/{id}/related` → `/artist/{id}/top?limit=3`.
  - `far(artist: str, limit: int = 15, http_get=None, api_key: str | None = None) -> list[Found]` — with a key: current artist's `artist.gettoptags` (top 5) = own tags; collect top tags of the top 10 similar artists; **adjacent tags** = those not in own tags and not in `TAG_STOPLIST`, ranked by how many similar artists carry them; take top 2; `tag.gettoptracks` (limit 30) each, random sample to `limit`; `via` = `"tag <tag>"`. Without a key: Deezer — genre of an artist = `genre_id` of the album of its first top track (`/album/{id}`); pick the first related artist whose genre differs from the current artist's; `/chart/{genre_id}/tracks`; `via` = `"genre <name>"`.
  - `TAG_STOPLIST = {"seen live", "favorites", "favourite", "favourites", "love", "awesome", "beautiful", "male vocalists", "female vocalists", "spotify"}` plus any tag that is only digits or ends in "s" after digits (decades like "90s").
  - `http_get(url: str, params: dict) -> dict` default wraps `requests.get(..., timeout=10).json()`; any exception → that call yields nothing.
  - Key comes from `os.environ["LASTFM_API_KEY"]` when `api_key` is None.

- [ ] **Step 1: Write the failing tests** with a fake `http_get` that returns canned JSON keyed on `params["method"]` (Last.fm) or the URL path (Deezer):

```python
def test_mid_uses_lastfm_similar_artists(): ...
    # artist.getsimilar -> ["B", "C"]; gettoptracks -> one track each
    assert {(f["artist"], f["band"]) for f in got} == {("B", "mid"), ("C", "mid")}
    assert got[0]["via"] == "similar to A"

def test_far_picks_adjacent_tags_not_own_tags(): ...
    # own tags: rock, indie; similar artists carry indie, shoegaze, shoegaze, seen live
    assert {f["via"] for f in got} == {"tag shoegaze"}

def test_mid_far_fall_back_to_deezer_without_key(monkeypatch):
    monkeypatch.delenv("LASTFM_API_KEY", raising=False)
    assert mid("A", http_get=fake_deezer) and far("A", http_get=fake_deezer)
    assert far("A", http_get=fake_deezer)[0]["via"].startswith("genre ")

def test_every_source_swallows_errors():
    boom = lambda url, params: (_ for _ in ()).throw(TimeoutError())
    assert near("t", "a", yt=Boom()) == [] and mid("a", http_get=boom, api_key="k") == []
    assert far("a", http_get=boom, api_key="k") == []
```

- [ ] **Step 2: Run** `python -m pytest tests/test_sources.py -v` — Expected: FAIL (ImportError).
- [ ] **Step 3: Implement** `sources.py` per the interfaces.
- [ ] **Step 4: Run** `python -m pytest tests/test_sources.py tests/test_candidates.py -v` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(sources): near/mid/far song sources from YouTube, Last.fm and Deezer`

---

### Task 4: Old-song chooser

**Files:**
- Create: `old_songs.py`
- Modify: `main.py` — `known_songs` also returns `"library": list[dict(id, uri, title, artist)]` (seed playlist + Liked Songs, deduped by id)
- Modify: `store.py` — `last_played(path: str) -> dict[str, float]` (track_id → newest `ts` as epoch seconds)
- Test: `tests/test_old_songs.py`

**Interfaces:**
- Produces: `choose_old(library: list[dict], last_played: dict[str, float], session_ids: set[str], now: float, n: int = 8, sample: int = 24, vec_fn=None, taste_vec: list[float] | None = None, rng=random.Random()) -> list[dict]` — returns up to `n` library dicts with added `"band": "old"`, `"via": "last heard <N> days ago"` or `"via": "never played here"`.
  - Excludes ids in `session_ids` and ids played within **3 days** of `now`.
  - Draws `sample` eligible tracks weighted by days since last heard (never played = 60 days; weight = `min(days, 60) + 1`), then if `vec_fn(title, artist) -> list|None` and `taste_vec` are given, keeps the top `n` by `brain.cosine` (no vector → cosine 0); else the first `n`. `vec_fn` is the only place features are fetched, so cost is bounded by `sample`.

- [ ] **Step 1: Write the failing tests**

```python
def test_recent_and_session_songs_are_excluded(): ...
    # a played 1 day ago, b in session, c played 10 days ago
    assert [s["id"] for s in got] == ["c"]

def test_all_recent_gives_no_old():
    assert choose_old(lib(["a"]), {"a": NOW - 3600}, set(), NOW) == []

def test_best_fit_wins_when_vectors_given(): ...
    assert got[0]["id"] == "close"   # vec [1,0] vs taste [1,0]; "far" has [0,1]

def test_via_says_when_last_heard():
    got = choose_old(lib(["a"]), {"a": NOW - 5 * 86400}, set(), NOW)
    assert got[0]["via"] == "last heard 5 days ago" and got[0]["band"] == "old"
```

- [ ] **Step 2: Run** `python -m pytest tests/test_old_songs.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** `choose_old`, `store.last_played`, and the `library` key in `main.known_songs` (update `tests/test_new_songs_only.py` only if it asserts the exact dict).
- [ ] **Step 4: Run** `python -m pytest tests/test_old_songs.py tests/test_new_songs_only.py -v` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(old-songs): bring back half-forgotten library songs that fit the vibe`

---

### Task 5: The pool and its background filler

**Files:**
- Modify: `store.py` — `pool` table + accessors
- Create: `pool.py`
- Test: `tests/test_pool.py`

**Interfaces:**
- Consumes: `sources.near/mid/far`, `old_songs.choose_old`, `pipeline.song_key`, `spotify_map.map_to_spotify`, `pipeline._get_cached_features`, `DiscoveryConfig`.
- Produces:
  - Table `pool(track_id TEXT PRIMARY KEY, side TEXT, band TEXT, title TEXT, artist TEXT, uri TEXT, via TEXT, born_plays INTEGER, created REAL)`.
  - `store.pool_add(path, entry: dict) -> bool` (False if `track_id` exists), `store.pool_list(path) -> list[dict]`, `store.pool_remove(path, track_id) -> None`, `store.play_count(path) -> int`.
  - `pool.prune(db_path: str, now: float) -> int` — removes near entries with `play_count - born_plays >= 2` and any other entry older than 24 h; returns how many.
  - `pool.Filler(sp, db_path, cfg: DiscoveryConfig, known: dict, *, extract_fn=None, near_fn=sources.near, mid_fn=sources.mid, far_fn=sources.far, old_fn=old_songs.choose_old, map_fn=spotify_map.map_to_spotify, now_fn=time.time)` with:
    - `fill_once(seed: dict, taste_vec: list[float] | None, session_ids: set[str], recent_artists: set[str]) -> dict[str, int]` — `seed = {"title", "artist"}` of the current track. Prunes, then for each band with a deficit calls its source, drops known songs (same rule as `pipeline.queue_next.is_known`), drops artists already in the pool or in `recent_artists` (last 10 plays), maps to Spotify, drops Spotify matches that are known, fetches features via `_get_cached_features(..., extract_fn=extract_fn)`, and `pool_add`s until the band is full. Old deficit calls `old_fn` with the library from `known["library"]` (no mapping needed; the library dict's `id` becomes the entry's `track_id`, `side="old"`, and `vec_fn` reads `master_vec` from `_get_cached_features`). New entries get `side="new"` and the Spotify match's `id` as `track_id`. Returns counts added per band. Never raises.
    - `start(get_context: Callable[[], dict | None]) -> None` / `stop() -> None` / `kick() -> None` — a daemon thread that waits on an `Event` (set by `kick()` or every 120 s), calls `get_context()` (returns the `fill_once` kwargs or None), and runs `fill_once`.

- [ ] **Step 1: Write the failing tests** with fake source functions and a `map_fn` that returns `{"id": "sp-"+title, "uri": ..., "title", "artist"}`:

```python
def test_fill_reaches_band_targets(tmp_path): ...
    assert counts == {"near": 10, "mid": 6, "far": 4, "old": 8}

def test_known_songs_and_known_matches_never_enter(tmp_path): ...

def test_same_song_from_two_bands_is_kept_once(tmp_path): ...
    assert len([e for e in store.pool_list(db) if e["title"] == "dup"]) == 1

def test_one_entry_per_artist_and_recent_artists_skipped(tmp_path): ...

def test_prune_drops_stale_near_after_two_plays_and_old_entries_after_a_day(tmp_path): ...

def test_failing_source_leaves_band_short_but_fill_continues(tmp_path): ...
    assert counts["mid"] == 0 and counts["near"] == 10
```

- [ ] **Step 2: Run** `python -m pytest tests/test_pool.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** the store accessors and `pool.py`. Pull the `is_known` rule out of `pipeline.queue_next` into `pipeline.make_is_known(known: dict, db_path: str, seen_tracks: set) -> Callable[[str, str, str | None], bool]` and use it in both places.
- [ ] **Step 4: Run** `python -m pytest tests/test_pool.py tests/test_new_songs_only.py tests/test_pipeline.py -v` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(pool): prepared pool of near/mid/far/old songs with background filler`

---

### Task 6: Queue from the pool

**Files:**
- Modify: `pipeline.py` — add `queue_from_pool`; `rank_and_pick` gains `chaos: float = 0.2` passed to `brain.pick_with_chaos` (the live fallback calls it with `0.0`)
- Modify: `explain.py` — receipts with `side`, `band`, `via`
- Test: `tests/test_queue_from_pool.py`

**Interfaces:**
- Consumes: `store.pool_list/pool_remove`, `picking.roll_side/roll_band/FAR_WEIGHTS`, `brain.rerank_candidate`, `controls.Controls`, `pipeline.queue_next` (fallback).
- Produces:
  - `queue_from_pool(sp, db_path, controls, taste_vec, cur_features, weights: dict, *, fallback=None, on_decision=None, rng=random.random) -> dict | None` — returns `None` without queuing if `controls.paused`. Rolls side (blend), then band (reach) for new; ranks that slice with `brain.rerank_candidate` (signals as in `rank_and_pick`; `yt_rank` = 1 for all; far uses `FAR_WEIGHTS`, others `weights`); queues the top entry's `uri` via `sp.add_to_queue`, removes it from the pool, calls `on_decision(scored, pick, mapped, reason)` with the same shapes `queue_next` uses. Empty pool → returns `fallback()` (the old live path).
  - `explain.make_pool_reason(entry: dict, score: float, dsp_flow: float | None) -> dict` → `{"track", "artist", "side", "band", "via", "score", "wildcard": band == "far"}`.
  - `explain.to_playlist_desc(reason)` handles both shapes; pool shape copy, ≤300 chars:
    - far: `"Far jump via {via} — {track} by {artist}{, BPM match X}."`
    - mid/near: `"New: {track} by {artist} ({via})."`
    - old: `"Old favorite: {track} by {artist} — {via}."`

- [ ] **Step 1: Write the failing tests**

```python
def test_pick_comes_from_rolled_band_and_leaves_pool(tmp_path): ...
    # reach 1.0, rng -> 0.99 for side (new) and band (far)
    assert reason["band"] == "far" and sp.queued == ["uri-far1"]

def test_queued_entry_leaves_pool(tmp_path): ...
    assert "far1" not in {e["track_id"] for e in store.pool_list(db)}

def test_blend_one_with_no_old_picks_new(tmp_path): ...

def test_empty_pool_falls_back_to_live_path(tmp_path):
    got = queue_from_pool(SP(), db, controls, [1, 0], None, W, fallback=lambda: {"track": "live"})
    assert got == {"track": "live"}

def test_paused_queues_nothing(tmp_path): ...
    assert got is None and sp.queued == []

def test_far_ranking_prefers_smooth_transition(tmp_path): ...
    # two far entries: one closer in taste, one with matching BPM/key -> BPM match wins

def test_playlist_desc_copy_for_each_side():
    assert to_playlist_desc(far_reason).startswith("Far jump via tag shoegaze — ")
    assert to_playlist_desc(old_reason).startswith("Old favorite: ")
```

- [ ] **Step 2: Run** `python -m pytest tests/test_queue_from_pool.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** `queue_from_pool`, the `chaos` parameter, and the explain changes.
- [ ] **Step 4: Run** `python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** `feat(pipeline): queue instantly from the pool by blend and reach`

---

### Task 7: Wire it into the engine

**Files:**
- Modify: `main.py` (`run`), `daemon.py` (veto auto-skip hook), `server.py` (pass controls through; expose reach/blend/paused in engine state), `app_gui.py` (no behavior change beyond passing through)
- Test: `tests/test_engine_wiring.py`

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `main.run(..., controls: Controls | None = None, on_queued=None)` — builds `Controls` from `load_config().discovery` when None; builds `pool.Filler` and starts it with a context function giving the current track's meta, `brain.blend_final(*build_taste(...))` as `taste_vec`, session ids (plays since run start) and the last 10 plays' artists; `queue_fn` calls `filler.kick()` then `queue_from_pool(..., fallback=<old queue_next call with chaos 0>)`; `on_queued(reason, mapped)` fires after each successful queue (the Discord bot hooks here). Filler stops when `stop_event` is set.
  - `daemon.poll_loop(..., should_skip=None)` — `should_skip(track_id) -> bool`; when the now-playing track is vetoed, call `sp.next_track()` once and `controls.clear_veto(id)`.
  - Server engine state JSON gains `"controls": {"reach", "blend", "paused"}`.

- [ ] **Step 1: Write the failing tests** (fake `sp` with `current_playback`, `next_track`, `add_to_queue`; fake filler):

```python
def test_vetoed_track_is_skipped_once_when_it_starts(): ...
    assert sp.skips == 1

def test_queue_fn_uses_pool_then_kicks_filler(tmp_path): ...

def test_engine_state_reports_controls(): ...
    assert state["controls"] == {"reach": 0.3, "blend": 0.33, "paused": False}
```

- [ ] **Step 2: Run** `python -m pytest tests/test_engine_wiring.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** the wiring.
- [ ] **Step 4: Run** `python -m pytest -q` — Expected: all pass.
- [ ] **Step 5: Commit** `feat(engine): run the pool filler and queue from the pool`

---

### Task 8: Discord remote

**Files:**
- Create: `remote_discord.py`
- Modify: `requirements.txt` (add `discord.py>=2.3`), `main.py` (start the bot when `DISCORD_BOT_TOKEN` is set), `app_gui.py` (setup fields + `.env` keys `DISCORD_BOT_TOKEN`, `DISCORD_CHANNEL_ID`, `DISCORD_OWNER_ID`, `LASTFM_API_KEY`)
- Test: `tests/test_remote_discord.py`

**Interfaces:**
- Consumes: `Controls`, `store.log_play`, `sp.current_playback/next_track`, `explain.to_playlist_desc`, `main.run(on_queued=...)`.
- Produces:
  - Pure, tested core:
    - `handle_button(custom_id: str, user_id: int, owner_id: int, controls, actions) -> str | None` — `None` for non-owners. `custom_id` values: `more:<track_id>` → `actions.like(track_id)` (logs reward **2.5**), reply `"Got it — more like this."`; `not:<track_id>` → if it's playing now `actions.skip()`, else `controls.veto(track_id)`, reply `"Skipped."` / `"It'll be skipped when it comes up."`; `wilder`/`calmer` → `controls.nudge("reach", ±0.1)`, reply `"Reach now 0.4."`; `moreold`/`morenew` → `controls.nudge("blend", ±0.1)`, reply `"Old songs now 0.43."`.
    - `handle_command(name: str, user_id: int, owner_id: int, controls, status_fn) -> str | None` — `status`, `pause`, `resume`; `None` for non-owners. Status text: now playing, reach, blend, paused, pool counts by band.
    - `pick_message(reason: dict, track_id: str) -> tuple[str, list[tuple[str, str]]]` — message text (`to_playlist_desc(reason)`) and button `(label, custom_id)` pairs: More like this, Not this, Wilder, Calmer, More old, More new.
  - Thin glue (not unit-tested; smoke-tested by hand): `start_bot(token, channel_id, owner_id, controls, actions, status_fn) -> Callable[[dict, str], None]` — runs a `discord.Client` with an app-command tree on its own thread and event loop; returns `post_pick(reason, track_id)` that schedules a message with a `discord.ui.View(timeout=None)` of the buttons via `asyncio.run_coroutine_threadsafe`. Any failure is logged; the engine keeps running.

- [ ] **Step 1: Write the failing tests**

```python
def test_other_users_are_ignored(tmp_path):
    assert handle_button("wilder", 2, 1, controls, actions) is None
    assert controls.reach == 0.3 and handle_command("pause", 2, 1, controls, status) is None

def test_wilder_and_more_old_nudge_settings(tmp_path):
    assert handle_button("wilder", 1, 1, controls, actions) == "Reach now 0.4."
    assert handle_button("moreold", 1, 1, controls, actions) == "Old songs now 0.43."

def test_not_this_skips_if_playing_else_vetoes(tmp_path): ...

def test_more_like_this_logs_strong_like(tmp_path): ...
    assert actions.liked == ["t1"]

def test_pick_message_has_all_six_buttons():
    _, buttons = pick_message(reason, "t1")
    assert [b[1] for b in buttons] == ["more:t1", "not:t1", "wilder", "calmer", "moreold", "morenew"]
```

- [ ] **Step 2: Run** `python -m pytest tests/test_remote_discord.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** the core, the glue, `main.run` startup when the token is present, and the setup fields.
- [ ] **Step 4: Run** `python -m pytest -q` — Expected: all pass. Then smoke test by hand with a real bot token: start the engine, play the seed playlist, confirm a pick message appears in the channel and each button replies.
- [ ] **Step 5: Commit** `feat(remote): Discord bot to steer reach, blend and picks from your phone`
