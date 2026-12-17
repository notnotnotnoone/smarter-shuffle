"""Entry point: build an authenticated Spotify client and run the daemon."""

import logging
import os

log = logging.getLogger(__name__)

SCOPE = (
    "user-read-playback-state "
    "user-modify-playback-state "
    "playlist-modify-public "
    "playlist-modify-private "
    "user-library-read"
)


def _load_dotenv(path: str = ".env") -> None:
    """Load KEY=VALUE pairs from .env into os.environ without overwriting."""
    try:
        if not os.path.isfile(path):
            return
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())
    except Exception as exc:
        log.debug("Failed to load %s: %s", path, exc)


def build_spotify():
    """Build spotipy client from env (CLIENT_ID/[SECRET]/REDIRECT). None if unavailable.

    New apps have no secret and use PKCE; older apps with a secret keep using it.
    """
    _load_dotenv()
    try:
        import spotipy
        from spotipy.oauth2 import SpotifyOAuth, SpotifyPKCE
    except Exception:
        return None
    try:
        from shuffle import paths

        kwargs = dict(
            client_id=os.environ.get("SPOTIFY_CLIENT_ID"),
            redirect_uri=os.environ.get("SPOTIFY_REDIRECT_URI"),
            scope=SCOPE,
            cache_path=paths.TOKEN_CACHE,
        )
        secret = os.environ.get("SPOTIFY_CLIENT_SECRET")
        if secret:
            auth = SpotifyOAuth(client_secret=secret, **kwargs)
        else:
            auth = SpotifyPKCE(**kwargs)
        return spotipy.Spotify(auth_manager=auth)
    except Exception as exc:
        log.warning("Failed to build Spotify client: %s", exc)
        return None


def _meta_fn(sp):
    cache: dict[str, dict] = {}

    def meta(tid):
        if tid in cache:
            return cache[tid]
        try:
            t = sp.track(tid) or {}
            arts = t.get("artists") or []
            artist = arts[0].get("name", "") if arts and isinstance(arts[0], dict) else ""
            out = {"title": t.get("name", ""), "artist": artist}
            if out["title"]:
                cache[tid] = out
            return out
        except Exception as exc:
            log.debug("sp.track(%s) failed: %s", tid, exc)
            return {"title": "", "artist": ""}

    return meta


def known_songs(sp, seed_playlist_id: str) -> dict:
    """Everything you already have: the whole seed playlist and all Liked Songs.

    Raises if either can't be read, because without them "new" means nothing.
    """
    from shuffle.engine.pipeline import song_key
    from shuffle.setup.spotify import describe_error

    ids, songs, seed_ids, library = set(), set(), [], {}
    for label, fetch, is_seed in (
        ("the seed playlist", lambda o: sp.playlist_items(seed_playlist_id, limit=50, offset=o), True),
        ("Liked Songs", lambda o: sp.current_user_saved_tracks(limit=50, offset=o), False),
    ):
        offset = 0
        try:
            while True:
                res = fetch(offset) or {}
                items = res.get("items") or []
                for item in items:
                    track = (item.get("item") or item.get("track")) if isinstance(item, dict) else None
                    if not track or not track.get("id"):
                        continue
                    artists = track.get("artists") or []
                    title = track.get("name", "")
                    artist = artists[0].get("name", "") if artists else ""
                    ids.add(track["id"])
                    songs.add(song_key(title, artist))
                    library[track["id"]] = {
                        "id": track["id"], "title": title, "artist": artist,
                        "uri": track.get("uri") or f"spotify:track:{track['id']}",
                    }
                    if is_seed:
                        seed_ids.append(track["id"])
                offset += len(items)
                if not items or not res.get("next"):
                    break
        except Exception as exc:
            raise RuntimeError(f"Could not read {label}: {describe_error(exc)}") from exc
    return {"ids": ids, "songs": songs, "seed_ids": seed_ids,
            "library": list(library.values())}


def select_seeds(prev_id: str, reward: float, db_path: str, og: list[str]) -> list[str]:
    """Pick up to 3 Spotify seed IDs for candidate discovery.

    Never seeds with a track the user just skipped/disliked (reward < 0).
    """
    from shuffle import store

    seeds: list[str] = []
    if prev_id and reward >= 0:
        seeds.append(prev_id)

    try:
        plays = store.get_recent(db_path, 50)
    except Exception:
        plays = []
    for p in plays:
        tid = p.get("track_id")
        if tid and (p.get("reward") or 0) >= 1.0 and tid != prev_id and tid not in seeds:
            seeds.append(tid)
            if len(seeds) >= 3:
                return seeds

    for tid in og or []:
        if tid and tid != prev_id and tid not in seeds:
            seeds.append(tid)
            if len(seeds) >= 3:
                break
    return seeds


def run(seed_playlist_id: str, db_path: str = "store.db", stop_event=None,
        on_tick=None, on_grade=None, on_decision=None, extract_fn=None,
        target_fn=None, controls=None, on_queued=None):
    from shuffle.engine import brain
    from shuffle.engine import daemon
    from shuffle.engine import explain
    from shuffle.engine import pipeline
    from shuffle.engine import pool
    from shuffle.remote import discord_bot as remote_discord
    from shuffle import store
    from shuffle import paths
    from shuffle.config import load_config
    from shuffle.engine.controls import Controls

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _load_dotenv()

    sp = build_spotify()
    if sp is None:
        raise RuntimeError("spotipy missing or Spotify env not configured")
    cfg = load_config(paths.CONFIG)
    store.init_db(db_path)
    controls = controls or Controls(db_path, cfg.discovery)
    known = known_songs(sp, seed_playlist_id)
    # Heard or queued this run: not to come back as an "old favorite".
    known.setdefault("session", set())
    og = known["seed_ids"][:50]
    log.info("%d songs you already have; new picks will skip them", len(known["ids"]))
    meta = _meta_fn(sp)

    filler = pool.Filler(sp, db_path, cfg.discovery, known, extract_fn=extract_fn, meta_fn=meta)
    start_plays = store.play_count(db_path)
    # Written on the filler thread, read on the queue path, so queuing never waits.
    state = {"now": None, "taste": None}

    def context():
        now = state["now"]
        if not now or controls.paused:
            return None
        state["taste"] = brain.blend_final(*pipeline.build_taste(db_path, og, meta))
        pipeline._get_cached_features(
            now["title"], now["artist"], db_path=db_path, extract_fn=extract_fn)
        session = store.get_recent(db_path, max(0, store.play_count(db_path) - start_plays))
        artists = {meta(p["track_id"]).get("artist", "") for p in store.get_recent(db_path, 10)}
        return {"seed": {"title": now["title"], "artist": now["artist"]},
                "taste_vec": state["taste"],
                "session_ids": {p["track_id"] for p in session} | {now["id"]},
                "recent_artists": (artists | {now["artist"]}) - {""}}

    def tick(playback):
        item = (playback or {}).get("item") or {}
        uri = ((playback or {}).get("context") or {}).get("uri", "")
        now = None
        if item.get("id") and playback.get("is_playing") and seed_playlist_id in uri:
            arts = item.get("artists") or [{}]
            now = {"id": item["id"], "title": item.get("name", ""),
                   "artist": arts[0].get("name", "")}
        changed = now and (not state["now"] or now["id"] != state["now"]["id"])
        state["now"] = now
        if now:
            known["session"].add(now["id"])
        if changed:
            filler.kick()
        if on_tick is not None:
            on_tick(playback)

    def status():
        now = state["now"]
        counts: dict = {}
        for entry in store.pool_list(db_path):
            counts[entry["band"]] = counts.get(entry["band"], 0) + 1
        return {"now": now and f"{now['title']} by {now['artist']}", "pool": counts}

    bot = None

    def decided(scored, pick, mapped, reason):
        for hook, args in ((on_decision, (scored, pick, mapped, reason)),
                           (on_queued, (reason, mapped)),
                           (bot, (reason, mapped.get("id")))):
            if hook is None:
                continue
            try:
                hook(*args)
            except Exception as exc:
                log.warning("Queue hook failed: %s", exc)

    def queue_fn(prev_id, reward):
        def live():
            seeds = select_seeds(prev_id, reward, db_path, og)
            return pipeline.queue_next(sp, db_path, seeds, og, meta, extract_fn=extract_fn,
                                       on_decision=decided, target_fn=target_fn,
                                       known=known, chaos=0.0)

        taste = pipeline.steer(state["taste"], target_fn() if target_fn else None)
        # The pick follows the song playing now, so read that one's analysis (cache only).
        now = state["now"]
        features = store.get_track_features(db_path, f"{now['artist']} - {now['title']}") if now else None
        reason = pipeline.queue_from_pool(
            sp, db_path, controls, taste, features, cfg.weights.as_dict(),
            known=known, fallback=live, on_decision=decided)
        filler.kick()
        return reason

    def should_skip(track_id):
        if not controls.is_vetoed(track_id):
            return False
        controls.clear_veto(track_id)
        return True

    def desc_fn(reason):
        try:
            text = explain.to_playlist_desc(reason)[:300]
            sp.playlist_change_details(seed_playlist_id, description=text)
            return text
        except Exception as exc:
            log.warning("Failed to update playlist description: %s", exc)
            return ""

    log.info("Starting daemon for seed playlist %s (%d OG tracks)", seed_playlist_id, len(og))
    bot = remote_discord.start_from_env(
        os.environ, controls, remote_discord.Actions(sp, db_path), status)
    if controls.paused:
        if bot is None:
            controls.set_paused(False)
            log.warning("Resumed: queuing was paused from Discord, and there is no remote to resume it")
        else:
            log.warning("Queuing is paused; send /resume in Discord")
    filler.start(context)
    try:
        daemon.poll_loop(sp, seed_playlist_id, db_path=db_path,
                         queue_fn=queue_fn, desc_fn=desc_fn,
                         stop_event=stop_event,
                         on_tick=tick, on_grade=on_grade, should_skip=should_skip)
    finally:
        filler.stop()
        if bot:
            bot.stop()
