"""Spotify checks and helpers used during setup: keys, playlist links, sign-in and your playlists.

Typos otherwise only surface later as a confusing OAuth page or a silent engine.
New apps sign in with PKCE (Client ID only); old apps that saved a Client Secret keep using it.
"""

from __future__ import annotations

import re

import requests

from shuffle import paths

TOKEN_URL = "https://accounts.spotify.com/api/token"
DASHBOARD_URL = "https://developer.spotify.com/dashboard"
SEED_NAME = "Smarter Shuffle Seed"
CLIENT_ID_RE = re.compile(r"[A-Za-z0-9]{32}")
API_URL = "https://api.spotify.com/v1"
PREMIUM_MESSAGE = (
    "Spotify is blocking this app: the Spotify account that owns your developer app needs "
    "an active Premium subscription. Subscribe that account (or create the app under a "
    "Premium account and add your listening account under User Management), then wait a "
    "few hours and try again. Manage apps: https://developer.spotify.com/dashboard"
)
ALLOWLIST_MESSAGE = (
    "Spotify refused this account because it is not allowed to use your app. Add its "
    "email under User Management for your app at https://developer.spotify.com/dashboard "
    "(up to five users)."
)


class SeedError(Exception):
    """A seed playlist couldn't be built; the message is safe to show to the user."""


def describe_error(exc: Exception) -> str:
    """Turn Spotify's raw API errors into something actionable."""
    msg = getattr(exc, "msg", "")
    text = " ".join(part for part in (str(exc), str(msg)) if part)
    low = text.lower()
    if "premium subscription required for the owner" in low:
        return PREMIUM_MESSAGE
    if "user may not be registered" in low or "not be registered" in low:
        return ALLOWLIST_MESSAGE
    return text or exc.__class__.__name__


def playlist_id(text: str) -> str | None:
    """Accept a playlist link, spotify: URI, or bare ID."""
    text = text.strip()
    m = re.search(r"playlist[/:]([A-Za-z0-9]{22})", text)
    if m:
        return m.group(1)
    return text if re.fullmatch(r"[A-Za-z0-9]{22}", text) else None


def check_client_id(client_id: str) -> tuple[bool, str]:
    """Client IDs are 32 letters/numbers. Catch obvious paste mistakes before OAuth."""
    cid = client_id.strip()
    if CLIENT_ID_RE.fullmatch(cid):
        return True, "Client ID saved."
    if "http" in cid or "/" in cid or "spotify" in cid.lower():
        return False, ("That looks like a link, not a Client ID. Open your app's Settings and "
                       "press \"View client ID\".")
    return False, ("A Spotify Client ID is exactly 32 letters and numbers (no spaces or dashes). "
                   "Press \"View client ID\" in your app's Settings and copy it again.")


def check_keys(client_id: str, client_secret: str, timeout: float = 10.0) -> tuple[bool, str]:
    """Try a client-credentials token (old apps that still have a secret). Returns (ok, message)."""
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
    # Spotify still issues tokens when the app owner lacks Premium, so make one real
    # Web API call now instead of discovering it later with an empty galaxy.
    try:
        token = (r.json() or {}).get("access_token", "")
    except (ValueError, AttributeError, TypeError):
        token = ""
    if token:
        ok, message = _probe_api(token, timeout)
        if not ok:
            return False, message
    return True, "Spotify accepted your keys."


def uses_pkce(env: dict) -> bool:
    """No Client Secret saved means this is a new-style app using PKCE."""
    return not env.get("SPOTIFY_CLIENT_SECRET")


def _probe_api(token: str, timeout: float) -> tuple[bool, str]:
    try:
        r = requests.get(
            API_URL + "/search",
            params={"q": "a", "type": "track", "limit": 1},
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
        )
    except requests.RequestException:
        return True, ""
    if r.status_code != 403:
        return True, ""
    try:
        body = r.json() or {}
        message = ((body.get("error") or {}).get("message") or "")
    except (ValueError, AttributeError):
        message = ""
    low = message.lower()
    if "premium subscription required" in low:
        return False, PREMIUM_MESSAGE
    if "user may not be registered" in low or "not be registered" in low:
        return False, ALLOWLIST_MESSAGE
    return False, f"Spotify accepted the keys but refused API access: {message or 'HTTP 403'}"


def oauth(env: dict, redirect_uri: str, state: str | None = None, open_browser: bool = False,
          cache_path: str = paths.TOKEN_CACHE):
    from spotipy.oauth2 import SpotifyOAuth, SpotifyPKCE

    from shuffle.engine.runner import SCOPE

    scope = SCOPE + " playlist-read-private"  # private playlists appear in the click-to-pick list
    if uses_pkce(env):
        return SpotifyPKCE(
            client_id=env["SPOTIFY_CLIENT_ID"],
            redirect_uri=redirect_uri,
            scope=scope,
            cache_path=cache_path,
            state=state,
            open_browser=open_browser,
        )
    return SpotifyOAuth(
        client_id=env["SPOTIFY_CLIENT_ID"],
        client_secret=env["SPOTIFY_CLIENT_SECRET"],
        redirect_uri=redirect_uri,
        scope=scope,
        cache_path=cache_path,
        state=state,
        open_browser=open_browser,
    )


def exchange_code(auth, code: str) -> None:
    """Finish the authorization-code exchange for either flow (their spotipy signatures differ)."""
    from spotipy.oauth2 import SpotifyPKCE

    if isinstance(auth, SpotifyPKCE):
        auth.get_access_token(code, check_cache=False)
    else:
        auth.get_access_token(code, as_dict=False, check_cache=False)


def authorize_blocking(auth) -> None:
    """Run the whole OAuth flow (opens the browser and waits locally) for either flow."""
    from spotipy.oauth2 import SpotifyPKCE

    if isinstance(auth, SpotifyPKCE):
        auth.get_access_token(check_cache=False)
    else:
        auth.get_access_token(as_dict=False, check_cache=False)


def client(env: dict, redirect_uri: str, cache_path: str = paths.TOKEN_CACHE):
    """A client that only uses the saved sign-in; None if there isn't one."""
    import spotipy

    auth = oauth(env, redirect_uri, cache_path=cache_path)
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


def liked_uris(sp, limit: int = 100) -> list[str]:
    """Track URIs from the user's Liked Songs, newest first."""
    uris: list[str] = []
    offset = 0
    while len(uris) < limit:
        res = sp.current_user_saved_tracks(limit=min(50, limit - len(uris)), offset=offset) or {}
        items = res.get("items") or []
        for item in items:
            track = item.get("track") if isinstance(item, dict) else None
            if not track or not track.get("id"):
                continue
            uris.append(track.get("uri") or f"spotify:track:{track['id']}")
            if len(uris) >= limit:
                break
        offset += len(items)
        if not items or not res.get("next"):
            break
    return uris


def _owned_seed_id(sp, user_id: str) -> str | None:
    """The user's existing 'Smarter Shuffle Seed' playlist, so retries don't pile up copies."""
    offset = 0
    while offset < 200:
        res = sp.current_user_playlists(limit=50, offset=offset) or {}
        items = res.get("items") or []
        for p in items:
            p = p or {}
            owner = (p.get("owner") or {}).get("id")
            if p.get("name") == SEED_NAME and p.get("id") and (owner == user_id or owner is None):
                return p["id"]
        offset += len(items)
        if not items or not res.get("next"):
            break
    return None


def liked_seed(sp, limit: int = 100) -> dict:
    """Create (or refresh) a private seed playlist from the user's Liked Songs."""
    uris = liked_uris(sp, limit)
    if len(uris) < 5:
        raise SeedError("You need at least 5 songs in Liked Songs to build a seed playlist. "
                        "Tap the heart on a few songs in Spotify, or pick one of your playlists instead.")
    me = sp.me() or {}
    user_id = me.get("id")
    if not user_id:
        raise SeedError("Spotify didn't say which account is signed in. Sign in again and retry.")
    pid = _owned_seed_id(sp, user_id)
    if pid:
        sp.playlist_replace_items(pid, uris)
    else:
        created = sp.user_playlist_create(
            user_id, SEED_NAME, public=False,
            description="Smarter Shuffle learns your taste from this playlist.",
        ) or {}
        pid = created.get("id")
        if not pid:
            raise SeedError("Spotify didn't return the new playlist. Try again.")
        for i in range(0, len(uris), 100):
            sp.playlist_add_items(pid, uris[i:i + 100])
    info = one_playlist(sp, pid) or {}
    return {
        "id": pid,
        "name": info.get("name") or SEED_NAME,
        "count": info.get("count") if info.get("count") is not None else len(uris),
        "image": info.get("image"),
    }
