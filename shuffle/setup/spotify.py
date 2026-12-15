"""Spotify checks used during setup: keys, playlist links, sign-in and your playlists.

Typos otherwise only surface later as a confusing OAuth page or a silent engine.
"""

from __future__ import annotations

import re

import requests

from shuffle import paths

TOKEN_URL = "https://accounts.spotify.com/api/token"


def playlist_id(text: str) -> str | None:
    """Accept a playlist link, spotify: URI, or bare ID."""
    text = text.strip()
    m = re.search(r"playlist[/:]([A-Za-z0-9]{22})", text)
    if m:
        return m.group(1)
    return text if re.fullmatch(r"[A-Za-z0-9]{22}", text) else None


def check_keys(client_id: str, client_secret: str, timeout: float = 10.0) -> tuple[bool, str]:
    """Try a client-credentials token. Returns (ok, message)."""
    try:
        r = requests.post(
            TOKEN_URL,
            data={"grant_type": "client_credentials"},
            auth=(client_id.strip(), client_secret.strip()),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        return True, f"Couldn't reach Spotify to verify ({exc.__class__.__name__}), so the keys were saved unchecked."
    if r.status_code in (400, 401):
        return False, ("Spotify rejected that Client ID and secret. Copy both again from your app's "
                       "Settings page (the secret is behind \"View client secret\").")
    if not r.ok:
        return True, f"Spotify returned HTTP {r.status_code} while verifying, so the keys were saved unchecked."
    return True, "Spotify accepted your keys."


def oauth(env: dict, redirect_uri: str, state: str | None = None, open_browser: bool = False):
    from spotipy.oauth2 import SpotifyOAuth

    from shuffle.engine.runner import SCOPE

    return SpotifyOAuth(
        client_id=env["SPOTIFY_CLIENT_ID"],
        client_secret=env["SPOTIFY_CLIENT_SECRET"],
        redirect_uri=redirect_uri,
        # The extra scope lets setup list private playlists so you can click one.
        scope=SCOPE + " playlist-read-private",
        cache_path=paths.TOKEN_CACHE,
        state=state,
        open_browser=open_browser,
    )


def client(env: dict, redirect_uri: str):
    """A client that only uses the saved sign-in; None if there isn't one."""
    import spotipy

    auth = oauth(env, redirect_uri)
    token = auth.cache_handler.get_cached_token()
    if not token:
        return None
    if auth.is_token_expired(token):
        token = auth.refresh_access_token(token["refresh_token"])
    return spotipy.Spotify(auth=token["access_token"])


def _summary(p: dict) -> dict:
    images = p.get("images") or []
    tracks = p.get("tracks") or p.get("items") or {}
    return {
        "id": p.get("id"),
        "name": p.get("name") or "Untitled",
        "count": tracks.get("total") if isinstance(tracks, dict) else None,
        "image": images[0].get("url") if images else None,
    }


def my_playlists(sp, limit: int = 200) -> list[dict]:
    out: list[dict] = []
    while len(out) < limit:
        res = sp.current_user_playlists(limit=50, offset=len(out)) or {}
        items = res.get("items") or []
        out += [_summary(p or {}) for p in items]
        if not items or not res.get("next"):
            break
    return [p for p in out if p["id"]]


def one_playlist(sp, pid: str) -> dict | None:
    try:
        return _summary(sp.playlist(pid))
    except Exception:
        return None
