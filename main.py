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
    """Build spotipy client from env (CLIENT_ID/SECRET/REDIRECT). None if unavailable."""
    _load_dotenv()
    try:
        import spotipy
        from spotipy.oauth2 import SpotifyOAuth
    except Exception:
        return None
    try:
        return spotipy.Spotify(auth_manager=SpotifyOAuth(
            client_id=os.environ.get("SPOTIFY_CLIENT_ID"),
            client_secret=os.environ.get("SPOTIFY_CLIENT_SECRET"),
            redirect_uri=os.environ.get("SPOTIFY_REDIRECT_URI"),
            scope=SCOPE,
        ))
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
    from pipeline import song_key

    ids, songs, seed_ids, library = set(), set(), [], {}
    for fetch, is_seed in (
        (lambda o: sp.playlist_items(seed_playlist_id, limit=50, offset=o), True),
        (lambda o: sp.current_user_saved_tracks(limit=50, offset=o), False),
    ):
        offset = 0
        while True:
            res = fetch(offset) or {}
            items = res.get("items") or []
            for item in items:
                track = item.get("track") if isinstance(item, dict) else None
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
    return {"ids": ids, "songs": songs, "seed_ids": seed_ids,
            "library": list(library.values())}


def select_seeds(prev_id: str, reward: float, db_path: str, og: list[str]) -> list[str]:
    """Pick up to 3 Spotify seed IDs for candidate discovery.

    Never seeds with a track the user just skipped/disliked (reward < 0).
    """
    import store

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
        target_fn=None):
    import daemon
    import explain
    import pipeline

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _load_dotenv()

    sp = build_spotify()
    if sp is None:
        raise RuntimeError("spotipy missing or Spotify env not configured")
    known = known_songs(sp, seed_playlist_id)
    og = known["seed_ids"][:50]
    log.info("%d songs you already have will not be queued", len(known["ids"]))
    meta = _meta_fn(sp)

    def queue_fn(prev_id, reward):
        seeds = select_seeds(prev_id, reward, db_path, og)
        return pipeline.queue_next(sp, db_path, seeds, og, meta, extract_fn=extract_fn,
                                   on_decision=on_decision, target_fn=target_fn,
                                   known=known)

    def desc_fn(reason):
        try:
            text = explain.to_playlist_desc(reason)[:300]
            sp.playlist_change_details(seed_playlist_id, description=text)
            return text
        except Exception as exc:
            log.warning("Failed to update playlist description: %s", exc)
            return ""

    log.info("Starting daemon for seed playlist %s (%d OG tracks)", seed_playlist_id, len(og))
    daemon.poll_loop(sp, seed_playlist_id, db_path=db_path,
                     queue_fn=queue_fn, desc_fn=desc_fn,
                     stop_event=stop_event,
                     on_tick=on_tick, on_grade=on_grade)


if __name__ == "__main__":
    import sys

    _load_dotenv()
    _seed = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SEED_PLAYLIST_ID", "")
    run(_seed)
