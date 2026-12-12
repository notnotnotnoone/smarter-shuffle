"""Map YouTube candidates to Spotify tracks. Never raises."""



def map_to_spotify(sp, title: str, artist: str):
    """Search Spotify for title/artist, return {id, uri, title, artist} or None.

    Never raises: any Spotify error or empty result returns None so the
    caller can skip instead of stalling the queue.
    """
    try:
        q = f"{(artist or '').strip()} {(title or '').strip()}".strip()
        if not q or not title:
            return None
        res = sp.search(q=q, type="track", limit=1)
        if not isinstance(res, dict):
            return None
        tracks = res.get("tracks", res)
        items = tracks.get("items", []) if isinstance(tracks, dict) else []
        if not items:
            return None
        t = items[0]
        tid = t.get("id")
        if not tid:
            return None
        arts = t.get("artists") or []
        aname = arts[0].get("name", "") if arts and isinstance(arts[0], dict) else ""
        return {
            "id": tid,
            "uri": t.get("uri") or f"spotify:track:{tid}",
            "title": t.get("name", "") or title,
            "artist": aname or artist,
        }
    except Exception:
        return None
