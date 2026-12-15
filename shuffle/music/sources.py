"""Where new songs come from, at three distances from what's playing.

near: YouTube Music "up next". mid: similar artists, one or two hops out.
far: neighbouring genres. Mid and far use Last.fm when LASTFM_API_KEY is set,
else Deezer. Every function returns [{title, artist, band, via}] and never raises.
"""

import collections
import logging
import os
import random
import re

from shuffle.music import candidates

log = logging.getLogger(__name__)

LASTFM = "https://ws.audioscrobbler.com/2.0/"
DEEZER = "https://api.deezer.com"
TAG_STOPLIST = {"seen live", "favorites", "favourite", "favourites", "love", "awesome",
                "beautiful", "male vocalists", "female vocalists", "spotify"}


def _http_get(url: str, params: dict) -> dict:
    import requests

    return requests.get(url, params=params, timeout=10).json()


def _found(title, artist, band, via) -> dict:
    return {"title": title, "artist": artist, "band": band, "via": via}


def near(title: str, artist: str, limit: int = 20, yt=None) -> list[dict]:
    try:
        if yt is None:
            yt = candidates.YTMusic()
        hit = yt.search(f"{artist} {title}".strip(), filter="songs", limit=1)
        video = hit[0]["videoId"]
        tracks = candidates.get_candidates([video], limit=limit, yt=yt)
    except Exception as exc:
        log.debug("near source failed for %s - %s: %s", artist, title, exc)
        return []
    return [_found(t["title"], t["artist"], "near", f"after {title}")
            for t in tracks if t["yt_id"] != video]


def _client(http_get, api_key):
    """(fetch, key): fetch never raises; an empty key means "use Deezer"."""
    get = http_get or _http_get
    key = os.environ.get("LASTFM_API_KEY", "").strip() if api_key is None else api_key

    def fetch(url, params=None):
        try:
            res = get(url, params or {})
            return res if isinstance(res, dict) else {}
        except Exception as exc:
            log.debug("source request failed (%s): %s", url, exc)
            return {}

    return fetch, key


def _lastfm(fetch, key, method, outer, inner, **params) -> list[dict]:
    res = fetch(LASTFM, {"method": method, "api_key": key, "format": "json", **params})
    items = (res.get(outer) or {}).get(inner) or []
    return [i for i in items if isinstance(i, dict) and i.get("name")]


def _similar(fetch, key, artist, limit=10) -> list[str]:
    return [a["name"] for a in _lastfm(fetch, key, "artist.getsimilar", "similarartists",
                                       "artist", artist=artist, limit=limit)]


def _deezer(fetch, path, **params) -> list[dict]:
    return [d for d in fetch(DEEZER + path, params).get("data") or [] if isinstance(d, dict)]


def _deezer_tracks(items, band, via) -> list[dict]:
    return [_found(t["title"], (t.get("artist") or {}).get("name", ""), band, via)
            for t in items if t.get("title")]


def _mid_lastfm(fetch, key, artist, limit) -> list[dict]:
    first = _similar(fetch, key, artist)
    second = [n for a in first[:3] for n in _similar(fetch, key, a)]
    names = [n for n in dict.fromkeys(first + second) if n.lower() != artist.lower()]
    random.shuffle(names)
    out: list[dict] = []
    for name in names:
        if len(out) >= limit:
            break
        for t in _lastfm(fetch, key, "artist.gettoptracks", "toptracks", "track",
                         artist=name, limit=3)[:3]:
            out.append(_found(t["name"], name, "mid", f"similar to {artist}"))
    return out


def _mid_deezer(fetch, artist, limit) -> list[dict]:
    me = _deezer(fetch, "/search/artist", q=artist, limit=1)
    out: list[dict] = []
    if me:
        for other in _deezer(fetch, f"/artist/{me[0]['id']}/related"):
            if len(out) >= limit:
                break
            top = _deezer(fetch, f"/artist/{other['id']}/top", limit=3)
            out += _deezer_tracks(top[:3], "mid", f"similar to {artist}")
    return out


def mid(artist: str, limit: int = 20, http_get=None, api_key: str | None = None) -> list[dict]:
    fetch, key = _client(http_get, api_key)
    try:
        out = _mid_lastfm(fetch, key, artist, limit) if key else []
        # A bad key or a Last.fm outage must not leave the band empty.
        return (out or _mid_deezer(fetch, artist, limit))[:limit]
    except Exception as exc:
        log.debug("mid source failed for %s: %s", artist, exc)
        return []


def _usable_tag(tag: str) -> bool:
    return tag not in TAG_STOPLIST and not re.fullmatch(r"\d+s?", tag)


def _tags(fetch, key, artist) -> list[str]:
    return [t["name"].lower() for t in _lastfm(fetch, key, "artist.gettoptags", "toptags",
                                               "tag", artist=artist)[:5]]


def _far_lastfm(fetch, key, artist, limit) -> list[dict]:
    own = set(_tags(fetch, key, artist))
    counts = collections.Counter(
        tag for name in _similar(fetch, key, artist)[:10]
        for tag in set(_tags(fetch, key, name)) if tag not in own and _usable_tag(tag)
    )
    pool: list[dict] = []
    for tag, _ in counts.most_common(2):
        for t in _lastfm(fetch, key, "tag.gettoptracks", "tracks", "track", tag=tag, limit=30):
            name = (t.get("artist") or {}).get("name", "")
            if name and name.lower() != artist.lower():
                pool.append(_found(t["name"], name, "far", f"tag {tag}"))
    return random.sample(pool, min(limit, len(pool)))


def _deezer_genre(fetch, artist_id) -> tuple[int, str] | None:
    top = _deezer(fetch, f"/artist/{artist_id}/top", limit=1)
    album_id = (top[0].get("album") or {}).get("id") if top else None
    if not album_id:
        return None
    album = fetch(f"{DEEZER}/album/{album_id}")
    gid = album.get("genre_id")
    if not gid or gid < 0:
        return None
    names = (album.get("genres") or {}).get("data") or []
    return gid, names[0].get("name", str(gid)) if names else str(gid)


def _far_deezer(fetch, artist, limit) -> list[dict]:
    me = _deezer(fetch, "/search/artist", q=artist, limit=1)
    if not me:
        return []
    mine = _deezer_genre(fetch, me[0]["id"])
    for other in _deezer(fetch, f"/artist/{me[0]['id']}/related")[:6]:
        genre = _deezer_genre(fetch, other["id"])
        if genre and (mine is None or genre[0] != mine[0]):
            items = _deezer(fetch, f"/chart/{genre[0]}/tracks", limit=limit)
            return _deezer_tracks(items, "far", f"genre {genre[1]}")[:limit]
    return []


def far(artist: str, limit: int = 15, http_get=None, api_key: str | None = None) -> list[dict]:
    fetch, key = _client(http_get, api_key)
    try:
        out = _far_lastfm(fetch, key, artist, limit) if key else []
        return out or _far_deezer(fetch, artist, limit)
    except Exception as exc:
        log.debug("far source failed for %s: %s", artist, exc)
        return []
