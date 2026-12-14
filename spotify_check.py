"""Check Spotify app keys and the seed playlist while you are still in setup.

Typos otherwise only surface later as a confusing OAuth page or a silent engine.
"""

from __future__ import annotations

import requests

TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"


def check_keys(client_id: str, client_secret: str, timeout: float = 10.0) -> tuple[bool, str, str | None]:
    """Try a client-credentials token. Returns (ok, message, access_token)."""
    try:
        r = requests.post(
            TOKEN_URL,
            data={"grant_type": "client_credentials"},
            auth=(client_id.strip(), client_secret.strip()),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        return True, f"Couldn't reach Spotify to verify ({exc.__class__.__name__}); continuing.", None
    if r.status_code in (400, 401):
        return False, ("Spotify rejected that Client ID / Secret. Copy both again from your app's page at "
                       "developer.spotify.com/dashboard (Settings > Client secret > View)."), None
    if not r.ok:
        return True, f"Spotify returned HTTP {r.status_code} while verifying; continuing.", None
    return True, "Spotify accepted your app keys.", r.json().get("access_token")


def check_playlist(playlist_id: str, token: str | None, timeout: float = 10.0) -> tuple[bool, str]:
    """Look the playlist up. A 404 may just mean it is private; the real sign-in can still read it."""
    if not token:
        return True, "Skipped the playlist check (no token)."
    try:
        r = requests.get(
            f"{API}/playlists/{playlist_id}",
            params={"fields": "name,tracks.total"},
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
        )
    except requests.RequestException as exc:
        return True, f"Couldn't reach Spotify to verify the playlist ({exc.__class__.__name__})."
    if r.ok:
        d = r.json()
        return True, f"Found playlist '{d.get('name', '?')}' ({d.get('tracks', {}).get('total', '?')} tracks)."
    if r.status_code in (403, 404):
        return True, ("Couldn't read that playlist yet. If it's private that's normal; "
                      "it's checked again after you sign in.")
    return True, f"Spotify returned HTTP {r.status_code} for that playlist; continuing."
