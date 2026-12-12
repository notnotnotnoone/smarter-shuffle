"""Entry point: build an authenticated Spotify client and run the daemon."""

SCOPE = "user-read-playback-state user-modify-playback-state playlist-modify-public"


def build_spotify():
    """Build spotipy client from env (CLIENT_ID/SECRET/REDIRECT). None if unavailable."""
    import os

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
    except Exception:
        return None


def _meta_fn(sp):
    def meta(tid):
        try:
            t = sp.track(tid) or {}
            arts = t.get("artists") or []
            artist = arts[0].get("name", "") if arts and isinstance(arts[0], dict) else ""
            return {"title": t.get("name", ""), "artist": artist}
        except Exception:
            return {"title": "", "artist": ""}
    return meta


def run(seed_playlist_id: str, db_path: str = "store.db"):
    import daemon
    import explain
    import pipeline

    sp = build_spotify()
    if sp is None:
        raise RuntimeError("spotipy missing or Spotify env not configured")
    try:
        items = (sp.playlist_items(seed_playlist_id, limit=50) or {}).get("items", [])
        og = [it["track"]["id"] for it in items
              if isinstance(it, dict) and it.get("track") and it["track"].get("id")]
    except Exception:
        og = []
    meta = _meta_fn(sp)

    def queue_fn(prev_id, reward):
        seeds = [prev_id] + [o for o in og[:2] if o != prev_id]
        return pipeline.queue_next(sp, db_path, seeds, og, meta)

    def desc_fn(reason):
        try:
            text = explain.to_playlist_desc(reason)[:300]
            sp.playlist_change_details(seed_playlist_id, description=text)
            return text
        except Exception:
            return ""

    daemon.poll_loop(sp, seed_playlist_id, db_path=db_path,
                     queue_fn=queue_fn, desc_fn=desc_fn)


if __name__ == "__main__":
    import os
    import sys

    _seed = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SEED_PLAYLIST_ID", "")
    run(_seed)
