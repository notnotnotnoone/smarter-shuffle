"""HTTP endpoints behind the setup page and terminal UI. Secrets go in; they are never sent back out."""

from __future__ import annotations

import html
import os
import secrets
import threading
from urllib.parse import urlparse

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, RedirectResponse

from shuffle import paths
from shuffle.envfile import read_env, save_env
from shuffle.remote.discord_check import check_discord
from shuffle.setup import jobs, spotify, state

LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def _fail(message: str) -> dict:
    return {"ok": False, "message": message}


def _served_here(uri: str) -> bool:
    url = urlparse(uri)
    return (url.hostname in LOCAL_HOSTS and url.port == state.PORT
            and url.path == "/callback")


def _done_page(error: str = "") -> HTMLResponse:
    """Shown in the browser tab when a sign-in was started from the terminal UI."""
    if error:
        body = f"<p class='bad'>{html.escape(error)}</p><p>Return to the terminal window to try again.</p>"
    else:
        body = "<p>Spotify sign-in finished. You can close this tab and return to the terminal window.</p>"
    page = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'><title>Smarter Shuffle</title>"
        "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#05060b;"
        "color:#e9edf5;font:1.1rem/1.6 system-ui,'Segoe UI',sans-serif;text-align:center;padding:2rem}"
        "p{max-width:30rem}.bad{color:#ff8080}</style></head><body><main><h1>✓</h1>"
        f"{body}</main></body></html>"
    )
    return HTMLResponse(page)


def create_router(engine) -> APIRouter:
    router = APIRouter()
    job = jobs.Job()
    session = {"oauth_state": None, "auth": None, "error": "", "waiting": False, "tui": False}
    names: dict = {}

    env_path = os.path.join(engine.root, ".env")
    token_cache = os.path.join(engine.root, ".cache")
    config_path = os.path.join(engine.root, "config.yaml")
    if not os.path.isfile(config_path):
        config_path = paths.CONFIG

    def current() -> dict:
        return state.read_state(env_path, config_path)

    def save(updates: dict) -> None:
        save_env(updates, env_path)
        os.environ.update(updates)  # a running engine picks the new values up
        engine.reload_config()

    def clear_token_cache() -> None:
        try:
            os.remove(token_cache)
        except OSError:
            pass

    def finish_signin(auth) -> None:
        token = auth.cache_handler.get_cached_token() or {}
        refresh = token.get("refresh_token")
        if not refresh:
            raise RuntimeError("Spotify didn't return a refresh token. Try signing in again.")
        save({"SPOTIFY_REFRESH_TOKEN": refresh})

    @router.get("/api/setup/status")
    def status():
        now = current()
        pid = now["playlist_id"]
        if pid and pid not in names and now["done"]["signin"]:
            try:
                sp = spotify.client(read_env(env_path), now["redirect_uri"], cache_path=token_cache)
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
        now = current()
        if not cid:
            return _fail("Paste the Client ID from your Spotify app's Settings.")
        if secret:
            ok, message = spotify.check_keys(cid, secret)
            if not ok:
                return _fail(message)
            updates = {"SPOTIFY_CLIENT_ID": cid, "SPOTIFY_CLIENT_SECRET": secret,
                       "SPOTIFY_REDIRECT_URI": now["redirect_uri"]}
        else:
            ok, message = spotify.check_client_id(cid)
            if not ok:
                return _fail(message)
            updates = {"SPOTIFY_CLIENT_ID": cid, "SPOTIFY_REDIRECT_URI": now["redirect_uri"]}
            if cid != now["client_id"]:
                # New apps use PKCE: no Client Secret is needed or stored.
                updates["SPOTIFY_CLIENT_SECRET"] = ""
        if cid != now["client_id"]:
            updates["SPOTIFY_REFRESH_TOKEN"] = ""  # a sign-in belongs to one app
            clear_token_cache()
            names.clear()
        save(updates)
        return {"ok": True, "message": message, "pkce": spotify.uses_pkce(read_env(env_path))}

    @router.post("/api/setup/signin")
    def signin(body: dict | None = None):
        env = read_env(env_path)
        if not current()["done"]["keys"]:
            return _fail("Add your Spotify Client ID first.")
        uri = current()["redirect_uri"]
        session["error"] = ""
        session["tui"] = str((body or {}).get("client", "")).lower() == "tui"
        if _served_here(uri):
            oauth_state = secrets.token_urlsafe(16)
            try:
                auth = spotify.oauth(env, uri, oauth_state, cache_path=token_cache)
            except KeyError:
                return _fail("Add your Spotify Client ID first.")
            # Keep this auth object: PKCE's code_verifier lives on it until the callback.
            session["oauth_state"], session["auth"] = oauth_state, auth
            return {"ok": True, "url": auth.get_authorize_url()}

        # A custom redirect address: let spotipy listen for it itself.
        session["oauth_state"], session["auth"] = None, None

        def wait():
            try:
                auth = spotify.oauth(env, uri, secrets.token_urlsafe(16), open_browser=True,
                                     cache_path=token_cache)
                spotify.authorize_blocking(auth)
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
        auth, session["auth"] = session.get("auth"), None
        from_terminal = session.get("tui", False)
        session["tui"] = False
        if error:
            session["error"] = "Spotify sign-in was cancelled."
        elif not expected or state != expected or not code:
            session["error"] = "That sign-in link expired. Press Sign in again."
        else:
            try:
                if auth is None:
                    auth = spotify.oauth(read_env(env_path), current()["redirect_uri"],
                                         cache_path=token_cache)
                spotify.exchange_code(auth, code)
                finish_signin(auth)
                session["error"] = ""
            except Exception as exc:
                session["error"] = f"Spotify didn't accept the sign-in: {exc}"
        if from_terminal:
            return _done_page(session["error"])
        return RedirectResponse("/setup")

    def signed_in_client():
        return spotify.client(read_env(env_path), current()["redirect_uri"], cache_path=token_cache)

    def client_or_none():
        try:
            return signed_in_client()
        except Exception:
            return None

    @router.get("/api/setup/playlists")
    def playlists():
        try:
            sp = signed_in_client()
            if sp is None:
                return {**_fail("Sign in to Spotify again to see your playlists."), "items": []}
            return {"ok": True, "items": spotify.my_playlists(sp)}
        except Exception as exc:
            return {**_fail(f"Couldn't load your playlists: {spotify.describe_error(exc)}"), "items": []}

    @router.post("/api/setup/playlist")
    def playlist(body: dict):
        pid = spotify.playlist_id(str(body.get("value", "")))
        if not pid:
            return _fail("That isn't a Spotify playlist link. In Spotify: right-click the playlist, "
                         "Share, Copy link.")
        found = None
        sp = client_or_none()
        if sp is not None:
            found = spotify.one_playlist(sp, pid)
            if found is None:
                return _fail("Couldn't open that playlist. Check it's yours or public, or pick one "
                             "from your list.")
            if found.get("count") == 0:
                return _fail("That playlist is empty. Pick one with songs, or build a seed playlist "
                             "from Liked Songs.")
        save({"SEED_PLAYLIST_ID": pid})
        if found:
            names[pid] = found
        return {"ok": True, "message": "Playlist saved.", "playlist": found}

    @router.post("/api/setup/playlist/from-liked")
    def playlist_from_liked():
        sp = client_or_none()
        if sp is None:
            return _fail("Sign in to Spotify first so Smarter Shuffle can read your Liked Songs.")
        try:
            found = spotify.liked_seed(sp)
        except spotify.SeedError as exc:
            return _fail(str(exc))
        except Exception as exc:
            return _fail(f"Couldn't build a seed playlist: {exc}")
        save({"SEED_PLAYLIST_ID": found["id"]})
        names[found["id"]] = found
        return {"ok": True, "message": f"Built “{found['name']}” from your Liked Songs.",
                "playlist": found}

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
