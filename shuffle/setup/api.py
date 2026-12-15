"""HTTP endpoints behind the setup page. Secrets go in; they are never sent back out."""

from __future__ import annotations

import os
import secrets
import threading
from urllib.parse import urlparse

from fastapi import APIRouter
from fastapi.responses import RedirectResponse

from shuffle import paths
from shuffle.envfile import read_env, save_env
from shuffle.remote.discord_check import check_discord
from shuffle.setup import jobs, spotify, state


def _fail(message: str) -> dict:
    return {"ok": False, "message": message}


def _served_here(uri: str) -> bool:
    url = urlparse(uri)
    return url.port == state.PORT and url.path == "/callback"


def create_router(engine) -> APIRouter:
    router = APIRouter()
    job = jobs.Job()
    session = {"oauth_state": None, "error": "", "waiting": False}
    names: dict = {}

    env_path = os.path.join(engine.root, ".env")
    config_path = os.path.join(engine.root, "config.yaml")
    if not os.path.isfile(config_path):
        config_path = paths.CONFIG

    def current() -> dict:
        return state.read_state(env_path, config_path)

    def save(updates: dict) -> None:
        save_env(updates, env_path)
        os.environ.update(updates)  # a running engine picks the new values up
        engine.reload_config()

    def finish_signin(auth) -> None:
        save({"SPOTIFY_REFRESH_TOKEN": auth.cache_handler.get_cached_token()["refresh_token"]})

    @router.get("/api/setup/status")
    def status():
        now = current()
        pid = now["playlist_id"]
        if pid and pid not in names and now["done"]["signin"]:
            try:
                sp = spotify.client(read_env(env_path), now["redirect_uri"])
                found = sp and spotify.one_playlist(sp, pid)
                if found:
                    names[pid] = found
            except Exception:
                pass
        return {**now, "playlist": names.get(pid), "signin_error": session["error"],
                "signin_waiting": session["waiting"]}

    @router.post("/api/setup/keys")
    def keys(body: dict):
        cid = str(body.get("client_id", "")).strip()
        secret = str(body.get("client_secret", "")).strip()
        if not cid or not secret:
            return _fail("Paste both the Client ID and the Client secret.")
        ok, message = spotify.check_keys(cid, secret)
        if not ok:
            return _fail(message)
        updates = {"SPOTIFY_CLIENT_ID": cid, "SPOTIFY_CLIENT_SECRET": secret,
                   "SPOTIFY_REDIRECT_URI": current()["redirect_uri"]}
        if cid != current()["client_id"]:
            updates["SPOTIFY_REFRESH_TOKEN"] = ""  # a sign-in belongs to one app
        save(updates)
        return {"ok": True, "message": message}

    @router.post("/api/setup/signin")
    def signin():
        env = read_env(env_path)
        if not current()["done"]["keys"]:
            return _fail("Add your Spotify keys first.")
        uri = current()["redirect_uri"]
        session["error"] = ""
        if _served_here(uri):
            session["oauth_state"] = secrets.token_urlsafe(16)
            return {"ok": True, "url": spotify.oauth(env, uri, session["oauth_state"]).get_authorize_url()}

        # A custom redirect address: let spotipy listen for it itself.
        def wait():
            try:
                auth = spotify.oauth(env, uri, open_browser=True)
                auth.get_access_token(as_dict=False)
                finish_signin(auth)
            except Exception as exc:
                session["error"] = f"Sign-in didn't finish: {exc}"
            finally:
                session["waiting"] = False

        if not session["waiting"]:
            session["waiting"] = True
            threading.Thread(target=wait, daemon=True).start()
        return {"ok": True, "message": "Approve access in the Spotify tab that just opened."}

    @router.get("/callback", include_in_schema=False)
    def callback(code: str = "", error: str = "", state: str = ""):
        expected, session["oauth_state"] = session["oauth_state"], None
        if error:
            session["error"] = "Spotify sign-in was cancelled."
        elif not expected or state != expected or not code:
            session["error"] = "That sign-in link expired. Press Sign in again."
        else:
            try:
                auth = spotify.oauth(read_env(env_path), current()["redirect_uri"])
                auth.get_access_token(code, as_dict=False, check_cache=False)
                finish_signin(auth)
                session["error"] = ""
            except Exception as exc:
                session["error"] = f"Spotify didn't accept the sign-in: {exc}"
        return RedirectResponse("/setup")

    def signed_in_client():
        return spotify.client(read_env(env_path), current()["redirect_uri"])

    @router.get("/api/setup/playlists")
    def playlists():
        try:
            sp = signed_in_client()
            if sp is None:
                return {**_fail("Sign in to Spotify again to see your playlists."), "items": []}
            return {"ok": True, "items": spotify.my_playlists(sp)}
        except Exception as exc:
            return {**_fail(f"Couldn't load your playlists: {exc}"), "items": []}

    @router.post("/api/setup/playlist")
    def playlist(body: dict):
        pid = spotify.playlist_id(str(body.get("value", "")))
        if not pid:
            return _fail("That isn't a Spotify playlist link. In Spotify: right-click the playlist, "
                         "Share, Copy link.")
        save({"SEED_PLAYLIST_ID": pid})
        return {"ok": True, "message": "Playlist saved."}

    @router.post("/api/setup/runtime")
    def runtime(body: dict):
        try:
            state.set_runtime(str(body.get("mode", "")), config_path)
        except ValueError as exc:
            return _fail(str(exc))
        return {"ok": True}

    @router.post("/api/setup/discord")
    def discord(body: dict):
        token, channel, owner = (str(body.get(k, "")).strip() for k in ("token", "channel_id", "owner_id"))
        if not (token and channel.isdigit() and owner.isdigit()):
            return _fail("Paste the bot token, and check both IDs are digits only.")
        ok, message = check_discord(token, channel, owner)
        if ok:
            save(dict(zip(state.DISCORD_KEYS, (token, channel, owner))))
        return {"ok": ok, "message": message}

    @router.post("/api/setup/lastfm")
    def lastfm(body: dict):
        key = str(body.get("key", "")).strip()
        if not key:
            return _fail("Paste your Last.fm API key.")
        save({"LASTFM_API_KEY": key})
        return {"ok": True, "message": "Saved."}

    @router.get("/api/setup/job")
    def job_state():
        return job.state()

    @router.post("/api/setup/job/{kind}")
    def start_job(kind: str):
        if kind not in jobs.PLANS:
            return _fail("Unknown task.")
        job.start(kind)
        return job.state()

    @router.post("/api/setup/finish")
    def finish():
        if not current()["ready"]:
            return _fail("Finish the steps above first.")
        engine.reload_config()
        threading.Thread(target=engine.rebuild_and_reconnect, daemon=True).start()
        if current()["runtime"] == "local":
            engine.start()
        return {"ok": True}

    return router
