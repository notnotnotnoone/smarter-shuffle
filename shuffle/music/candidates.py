"""Candidate discovery via ytmusicapi watch playlists.

Global constraints: never block queue; no LLM; galaxy.json only
(downstream concern). This module only builds candidate dicts and
never touches playback or the network beyond a bounded YTMusic call.
"""

try:
    from ytmusicapi import YTMusic
except Exception:  # pragma: no cover - import-time fallback when dep missing
    YTMusic = None


def dedupe(cands: list[dict]) -> list[dict]:
    """Remove duplicate yt_id entries, preserving first occurrence order."""
    seen: set[str] = set()
    out: list[dict] = []
    for c in cands:
        key = c.get("yt_id")
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def _parse_track(raw: dict) -> dict | None:
    vid = raw.get("videoId") or raw.get("video_id")
    if not vid:
        return None
    artists = raw.get("artists") or []
    if artists and isinstance(artists, list):
        first = artists[0]
        artist = first.get("name") if isinstance(first, dict) else str(first)
    else:
        artist = raw.get("artist", "")
    return {"yt_id": vid, "title": raw.get("title", ""), "artist": artist or ""}


def get_candidates(seed_track_ids: list[str], limit: int = 50, yt=None) -> list[dict]:
    """Fetch up to `limit` related candidates from watch playlists.

    Uses the first 3 seeds, 20 tracks each, skipping failed seeds.
    Returns deduped [{yt_id, title, artist}]. Never raises on API
    errors or a missing ytmusicapi install -- returns [] instead.
    """
    if not seed_track_ids or (yt is None and YTMusic is None):
        return []
    try:
        yt = yt or YTMusic()
    except Exception:
        return []
    raw_all: list[dict] = []
    for seed in seed_track_ids[:3]:
        try:
            pl = yt.get_watch_playlist(videoId=seed, limit=20)
        except Exception:
            continue
        tracks = pl.get("tracks", []) if isinstance(pl, dict) else []
        for t in tracks:
            try:
                parsed = _parse_track(t)
            except Exception:
                continue
            if parsed:
                raw_all.append(parsed)
    return dedupe(raw_all)[:limit]
