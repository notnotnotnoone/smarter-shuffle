"""Tiny HTTP client for the local server, used by the terminal UI.

The terminal UI talks to the same `/api/setup/*` endpoints as the browser page, so both
fronts share one implementation and can even run at the same time.
"""

from __future__ import annotations

from urllib.parse import urlsplit

import requests


class ApiError(Exception):
    """The local server couldn't be reached or sent an unexpected reply."""


class Api:
    def __init__(self, base_url: str = "http://127.0.0.1:27182", timeout: float = 15.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()

    def _request(self, method: str, path: str, body: dict | None = None, timeout: float | None = None):
        url = path if path.startswith(("http://", "https://")) else self.base_url + path
        try:
            res = self._session.request(method, url, json=body, timeout=timeout or self.timeout)
        except requests.RequestException as exc:
            raise ApiError("Can't reach Smarter Shuffle's local server.") from exc
        if res.status_code >= 400:
            raise ApiError(f"The local server answered {res.status_code}.")
        try:
            return res.json()
        except ValueError as exc:
            raise ApiError("The local server sent an unexpected reply.") from exc

    # ---- setup
    def status(self) -> dict:
        return self._request("GET", "/api/setup/status", timeout=5)

    def keys(self, client_id: str, client_secret: str = "") -> dict:
        return self._request("POST", "/api/setup/keys",
                             {"client_id": client_id, "client_secret": client_secret}, timeout=25)

    def signin(self, client: str = "tui") -> dict:
        return self._request("POST", "/api/setup/signin", {"client": client}, timeout=10)

    def playlists(self) -> dict:
        return self._request("GET", "/api/setup/playlists", timeout=60)

    def playlist(self, value: str) -> dict:
        return self._request("POST", "/api/setup/playlist", {"value": value}, timeout=30)

    def seed_liked(self) -> dict:
        return self._request("POST", "/api/setup/playlist/from-liked", {}, timeout=90)

    def runtime(self, mode: str) -> dict:
        return self._request("POST", "/api/setup/runtime", {"mode": mode})

    def discord(self, token: str, channel_id: str, owner_id: str) -> dict:
        return self._request("POST", "/api/setup/discord",
                             {"token": token, "channel_id": channel_id, "owner_id": owner_id},
                             timeout=30)

    def lastfm(self, key: str) -> dict:
        return self._request("POST", "/api/setup/lastfm", {"key": key})

    def job(self) -> dict:
        return self._request("GET", "/api/setup/job", timeout=5)

    def start_job(self, kind: str) -> dict:
        return self._request("POST", f"/api/setup/job/{kind}", {})

    def finish(self) -> dict:
        return self._request("POST", "/api/setup/finish", {}, timeout=20)

    # ---- engine
    def engine(self) -> dict:
        return self._request("GET", "/api/state", timeout=5)

    def engine_start(self) -> dict:
        return self._request("POST", "/api/engine/start", {}, timeout=20)

    # ---- OAuth paste-back
    def complete_callback(self, pasted_url: str) -> dict:
        """Hand a pasted redirect URL to the local callback, even if the browser couldn't reach it."""
        parts = urlsplit(pasted_url.strip())
        if parts.path != "/callback":
            raise ApiError("That doesn't look like the link Spotify sent you back to "
                           "(it should contain /callback).")
        target = self.base_url + parts.path + (f"?{parts.query}" if parts.query else "")
        try:
            self._session.get(target, timeout=20, allow_redirects=False)
        except requests.RequestException as exc:
            raise ApiError("Can't reach Smarter Shuffle's local server.") from exc
        return self.status()
