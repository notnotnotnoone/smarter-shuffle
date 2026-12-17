"""The local server: setup page, galaxy, engine state and live events.

    python start.py                      # http://127.0.0.1:27182
    cd frontend; npm run dev             # optional: hot-reload UI at http://localhost:5173

Only listens on this computer and ignores requests from other websites.
"""

import asyncio
import collections
import json
import logging
import os
import threading
import time
import uuid
from urllib.parse import urlparse

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from shuffle.engine import explain
from shuffle.galaxy import model as galaxy_model
from shuffle.engine import runner as main_mod
from shuffle.cloud import runtime_client
from shuffle import store
from shuffle.config import load_config
from shuffle.engine.controls import Controls
from shuffle import paths
from shuffle.envfile import read_env, save_env
from shuffle.setup import api as setup_api
from shuffle.setup import state as setup_state
from shuffle.setup.spotify import describe_error, playlist_id

log = logging.getLogger(__name__)

ROOT = paths.ROOT
PORT = setup_state.PORT
DIST = paths.DIST
LOCAL_HOSTS = ("localhost", "127.0.0.1")
CONFIG_KEYS = ("seed_playlist", "disliked_playlist", "client_id", "client_secret", "redirect_uri")
ENV_NAMES = {"seed_playlist": "SEED_PLAYLIST_ID", "client_id": "SPOTIFY_CLIENT_ID",
             "client_secret": "SPOTIFY_CLIENT_SECRET", "redirect_uri": "SPOTIFY_REDIRECT_URI",
             "disliked_playlist": "DISLIKED_PLAYLIST_ID"}
RANDOM_FIX = {
    "modal": "Modal did not analyze them. Deploy from the setup page (/setup), then Rebuild galaxy.",
    "local": "No audio model here. Switch to the cloud on the setup page (/setup) or pip install librosa soundfile.",
}


def _key(title: str, artist: str) -> tuple:
    return (title or "").strip().lower(), (artist or "").strip().lower()


def _track_meta(track: dict):
    if not track or not track.get("id"):
        return None
    artists = track.get("artists") or []
    return {"id": track["id"], "title": track.get("name", ""),
            "artist": artists[0].get("name", "") if artists else ""}


def reward_kind(reward: float) -> str:
    if reward >= 2:
        return "replay"
    if reward >= 1:
        return "full"
    return "skip_ick" if reward <= -1 else "skip_meh"


class Engine:
    """Owns the settings, the galaxy and the listening loop."""

    def __init__(self, root: str = ROOT, sp_factory=None, extract_fn=None,
                 max_tracks: int = 500):
        self.root = root
        self.db_path = os.path.join(root, "store.db")
        self.env_path = os.path.join(root, ".env")
        self.sp_factory = sp_factory or main_mod.build_spotify
        self._extract_override = extract_fn
        self.max_tracks = max_tracks
        store.init_db(self.db_path)
        self.controls = Controls(self.db_path,
                                 load_config(paths.CONFIG).discovery)
        self.config = self._load_config()
        self.model = {"tracks": [], "systems": []}
        self.vectors: dict = {}
        self.meta: dict = {}
        self.route = {"active": False, "system_ids": [], "step_idx": 0}
        self.now_playing = None
        self.last_decision = None
        self.events = collections.deque(maxlen=20)
        self.logs = collections.deque(maxlen=50)
        self.clients: set = set()  # (event loop, queue) per open page
        self._thread = None
        self._stop = threading.Event()
        self._build_lock = threading.Lock()

    # ---- settings

    def _load_config(self) -> dict:
        self._import_old_settings()
        env = read_env(self.env_path)
        cfg = {k: env.get(ENV_NAMES[k], "") for k in CONFIG_KEYS}
        cfg["redirect_uri"] = cfg["redirect_uri"] or setup_state.REDIRECT
        return cfg

    def _import_old_settings(self) -> None:
        """Older versions also saved settings to a JSON file; fold it into .env once."""
        old = os.path.join(self.root, "spotify-algo-config.json")
        try:
            with open(old, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            return
        save_env({ENV_NAMES[k]: v for k, v in saved.items() if k in ENV_NAMES and v}, self.env_path)
        os.replace(old, old + ".imported")

    def reload_config(self) -> None:
        self.config = self._load_config()

    def save_config(self, updates: dict) -> dict:
        changed = {}
        for key in CONFIG_KEYS:
            if key not in updates:
                continue
            value = str(updates[key]).strip()
            if key == "disliked_playlist":
                changed[key] = value
                if value:
                    self.log_line("Disliked playlist is saved, but the engine does not act on it yet.")
            elif value:  # a blank field keeps what was saved
                changed[key] = value
        self.config.update(changed)
        if changed:
            save_env({ENV_NAMES[k]: v for k, v in changed.items()}, self.env_path)
        return self.summary()

    def summary(self) -> dict:
        c = self.config
        return {"seed_playlist": c["seed_playlist"], "disliked_playlist": c["disliked_playlist"],
                "client_id": c["client_id"], "has_client_secret": bool(c["client_secret"]),
                "redirect_uri": c["redirect_uri"]}

    def _spotify(self):
        for key, name in ENV_NAMES.items():
            if self.config[key]:
                os.environ[name] = self.config[key]
        sp = self.sp_factory()
        if sp is None:
            raise RuntimeError("Spotify is not set up. Open Engine and add your app keys.")
        return sp

    # ---- events

    def broadcast(self, kind: str, payload) -> None:
        self._send({"type": kind, "payload": payload})

    def _send(self, message) -> None:
        for loop, queue in list(self.clients):
            try:
                loop.call_soon_threadsafe(queue.put_nowait, message)
            except RuntimeError:
                self.clients.discard((loop, queue))

    def log_line(self, text: str) -> None:
        self.logs.append(text)
        self.broadcast("log_line", text)

    def state(self) -> dict:
        running = bool(self._thread and self._thread.is_alive() and not self._stop.is_set())
        return {"engine_state": "running" if running else "idle",
                "now_playing": self.now_playing, "route": self.route,
                "controls": {"reach": self.controls.reach, "blend": self.controls.blend,
                             "paused": self.controls.paused},
                "last_decision": self.last_decision, "recent_events": list(self.events),
                "blacklist": [], "logs": list(self.logs)}

    def _push_state(self) -> None:
        self.broadcast("state_snapshot", self.state())

    # ---- galaxy

    def galaxy(self) -> dict:
        return {**self.model, "config": self.summary()}

    def features(self, title: str, artist: str):
        if self._extract_override:
            return self._extract_override(title, artist)
        cfg = load_config(paths.CONFIG)
        return runtime_client.extract_track(title, artist, db_path=self.db_path, cfg=cfg)

    def library(self, sp) -> list:
        """Seed playlist, Liked Songs and play history, de-duplicated."""
        found: dict = {}
        problems: list[str] = []

        def pages(label, fetch):
            offset = 0
            try:
                while len(found) < self.max_tracks:
                    res = fetch(offset) or {}
                    items = res.get("items") or []
                    for item in items:
                        meta = _track_meta(item.get("item") or item.get("track"))
                        if meta and len(found) < self.max_tracks:
                            found.setdefault(meta["id"], meta)
                    offset += len(items)
                    if not items or not res.get("next"):
                        break
            except Exception as exc:
                line = f"Could not read {label}: {describe_error(exc)}"
                problems.append(line)
                self.log_line(line)

        seed = self._seed()
        if seed:
            pages("the seed playlist", lambda o: sp.playlist_items(seed, limit=100, offset=o))
        pages("Liked Songs", lambda o: sp.current_user_saved_tracks(limit=50, offset=o))
        for play in store.get_recent(self.db_path, self.max_tracks):
            tid = play.get("track_id")
            if tid and tid not in found and len(found) < self.max_tracks:
                try:
                    meta = _track_meta(sp.track(tid))
                except Exception:
                    meta = None
                if meta:
                    found[tid] = meta
        if len(found) >= self.max_tracks:
            self.log_line(f"Library capped at {self.max_tracks} songs.")
        if not found and problems:
            raise RuntimeError(problems[0])
        return list(found.values())

    def rebuild(self) -> None:
        with self._build_lock:
            store.drop_stub_features(self.db_path)  # retry anything that came out random
            tracks = self.library(self._spotify())
            self.log_line(f"Mapping {len(tracks)} songs...")
            vectors, meta = {}, {}
            for i, t in enumerate(tracks, 1):
                meta[t["id"]] = t
                try:
                    vec = (self.features(t["title"], t["artist"]) or {}).get("master_vec")
                except Exception as exc:
                    log.warning("Skipping %s: %s", t["title"], exc)
                    vec = None
                if vec:
                    vectors[t["id"]] = vec
                if i % 25 == 0:
                    self.log_line(f"Listened to {i}/{len(tracks)} songs")
            self.model = galaxy_model.build(
                [{**meta[i], "vector": v} for i, v in vectors.items()])
            self.vectors = vectors
            self.meta.update(meta)
            self.route = {"active": False, "system_ids": [], "step_idx": 0}
            stubs = sum(len(v) == 128 for v in vectors.values())
            if stubs:
                runtime = load_config(paths.CONFIG).runtime
                self.log_line(f"{stubs} songs have random positions. {RANDOM_FIX[runtime]}")
            self.log_line(f"Galaxy ready: {len(self.model['tracks'])} songs, "
                          f"{len(self.model['systems'])} systems.")

    def rebuild_and_reconnect(self) -> None:
        """Background build: afterwards close sockets so pages reconnect and reload."""
        try:
            self.rebuild()
        except Exception as exc:
            self.log_line(f"Could not build the galaxy: {exc}")
            return
        self._send(None)

    # ---- listening loop

    def _seed(self) -> str:
        raw = self.config["seed_playlist"]
        return playlist_id(raw) or raw

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            if not self._stop.is_set():
                return
            self._thread.join(timeout=10)
            if self._thread.is_alive():
                self.log_line("Still stopping, try Start again in a moment.")
                return
        if not self._seed():
            self.log_line("Add a seed playlist first.")
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._seed(),), daemon=True)
        self._thread.start()
        self._push_state()

    def _run(self, seed: str) -> None:
        try:
            self._spotify()  # exports the saved keys for main.run
            main_mod.run(seed, self.db_path, stop_event=self._stop,
                         on_tick=self.on_tick, on_grade=self.on_grade,
                         on_decision=self.on_decision, extract_fn=self.features,
                         target_fn=self.route_target, controls=self.controls)
        except Exception as exc:
            self.log_line(f"Engine stopped: {exc}")
        finally:
            self._stop.set()
            self._push_state()

    def stop(self) -> None:
        self._stop.set()
        self.now_playing = None
        self._push_state()

    def on_tick(self, playback) -> None:
        item = (playback or {}).get("item") or {}
        meta = _track_meta(item)
        if not meta or self._stop.is_set():
            return
        self.meta[meta["id"]] = meta
        self.now_playing = {"track_id": meta["id"], "title": meta["title"], "artist": meta["artist"],
                            "progress_ms": playback.get("progress_ms") or 0,
                            "duration_ms": item.get("duration_ms") or 0,
                            "is_playing": bool(playback.get("is_playing"))}
        self.broadcast("playback_tick", self.now_playing)

    def on_grade(self, track_id: str, reward: float, skipped_at_ms) -> None:
        meta = self.meta.get(track_id, {})
        event = {"id": uuid.uuid4().hex, "ts": int(time.time() * 1000), "track_id": track_id,
                 "title": meta.get("title", ""), "artist": meta.get("artist", ""),
                 "kind": reward_kind(reward), "reward": reward}
        if skipped_at_ms is not None:
            event["at_ms"] = skipped_at_ms
        self.events.appendleft(event)
        self.broadcast("reward_event", event)

    def on_decision(self, scored: list, chosen: dict, mapped: dict, reason: dict) -> None:
        ids = {_key(t["title"], t["artist"]): t["id"] for t in self.model["tracks"]}

        def candidate(c):
            picked = c.get("yt_id") == chosen.get("yt_id")
            tid = mapped["id"] if picked else ids.get(_key(c.get("title"), c.get("artist")),
                                                      f"yt:{c.get('yt_id')}")
            return {"track_id": tid, "title": c.get("title", ""), "artist": c.get("artist", ""),
                    "score": c.get("score", 0), "cosine": c.get("cosine", 0),
                    "yt_rank": c.get("yt_rank", 0), "novelty": c.get("novelty", 0)}

        self.meta[mapped["id"]] = mapped
        self._add_planet(mapped, chosen)
        ranked = sorted(scored, key=lambda c: c.get("score", 0), reverse=True) or [chosen]
        why = (f"Closest to what you liked ({reason.get('top_pos')}), "
               f"found via {reason.get('yt_source')}.")
        if reason.get("wildcard"):
            why = f"Wildcard pick, found via {reason.get('yt_source')}."
        if "band" in reason:
            why = explain.to_playlist_desc(reason)
        self.last_decision = {
            "id": uuid.uuid4().hex, "ts": int(time.time() * 1000),
            "candidates": [candidate(c) for c in ranked[:5]],
            "chosen": {**candidate(chosen), "wildcard": bool(reason.get("wildcard"))},
            "reason_text": why}
        self.broadcast("queue_decision", self.last_decision)
        self._advance_route()

    def _add_planet(self, mapped: dict, chosen: dict) -> None:
        if any(t["id"] == mapped["id"] for t in self.model["tracks"]):
            return
        try:
            feat = self.features(chosen.get("title", ""), chosen.get("artist", ""))
        except Exception:
            feat = None
        vec = (feat or {}).get("master_vec")
        if not vec:
            return
        planet = galaxy_model.place({**mapped, "vector": vec}, self.model, self.vectors)
        if planet:
            self.vectors[mapped["id"]] = vec
            self.model = {**self.model, "tracks": self.model["tracks"] + [planet]}
            self.broadcast("planet_added", planet)

    # ---- route steering

    def set_route(self, system_ids: list) -> None:
        known = {s["id"] for s in self.model["systems"]}
        ids = [i for i in system_ids if i in known][:6]
        self.route = {"active": bool(ids), "system_ids": ids, "step_idx": 0}
        self._push_state()

    def route_target(self):
        """Average vector of the system the route is currently heading for."""
        route = self.route
        if not route["active"]:
            return None
        system = route["system_ids"][route["step_idx"]]
        vecs = [self.vectors[t["id"]] for t in self.model["tracks"]
                if t["system_id"] == system and t["id"] in self.vectors]
        return [sum(col) / len(vecs) for col in zip(*vecs)] if vecs else None

    def _advance_route(self) -> None:
        if not self.route["active"]:
            return
        step = self.route["step_idx"] + 1
        if step >= len(self.route["system_ids"]):
            self.route = {"active": False, "system_ids": [], "step_idx": 0}
        else:
            self.route = {**self.route, "step_idx": step}
        self._push_state()


class _Forward(logging.Handler):
    """Show the engine's own log messages in the page."""

    def __init__(self, engine: Engine):
        super().__init__(logging.INFO)
        self.engine = engine

    def emit(self, record):
        if record.name.startswith("shuffle.engine"):
            self.engine.log_line(record.getMessage())


def _local_origin(headers) -> bool:
    origin = headers.get("origin")
    return not origin or urlparse(origin).hostname in LOCAL_HOSTS


def create_app(engine: Engine, dist_dir: str | None = None) -> FastAPI:
    app = FastAPI()
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(LOCAL_HOSTS))

    @app.middleware("http")
    async def only_local_pages(request: Request, call_next):
        if not _local_origin(request.headers):
            return JSONResponse({"error": "forbidden"}, status_code=403)
        return await call_next(request)

    @app.get("/api/galaxy")
    def get_galaxy():
        return engine.galaxy()

    @app.get("/api/state")
    def get_state():
        return engine.state()

    @app.post("/api/config")
    def post_config(body: dict):
        return {"config": engine.save_config(body)}

    @app.post("/api/engine/start")
    def start():
        engine.start()
        return engine.state()

    @app.post("/api/engine/stop")
    def stop():
        engine.stop()
        return engine.state()

    @app.post("/api/flight-path")
    def set_route(body: dict):
        engine.set_route(list(body.get("system_ids") or []))
        return engine.state()

    @app.delete("/api/flight-path")
    def clear_route():
        engine.set_route([])
        return engine.state()

    @app.post("/api/galaxy/rebuild")
    def rebuild():
        try:
            engine.rebuild()
        except Exception as exc:
            engine.log_line(f"Could not build the galaxy: {exc}")
            return JSONResponse({"error": str(exc)}, status_code=500)
        return {"ok": True}

    @app.websocket("/ws")
    async def ws(socket: WebSocket):
        if not _local_origin(socket.headers):
            await socket.close(code=1008)
            return
        await socket.accept()
        queue: asyncio.Queue = asyncio.Queue()
        client = (asyncio.get_running_loop(), queue)
        engine.clients.add(client)

        async def send():
            await socket.send_json({"type": "state_snapshot", "payload": engine.state()})
            while (message := await queue.get()) is not None:
                await socket.send_json(message)
            await socket.close()

        async def receive():
            while True:
                await socket.receive_text()

        tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if not isinstance(task.exception(), (WebSocketDisconnect, type(None))):
                    log.debug("socket ended: %s", task.exception())
        finally:
            engine.clients.discard(client)
            for task in tasks:
                task.cancel()

    app.include_router(setup_api.create_router(engine))

    @app.get("/setup", include_in_schema=False)
    def setup_page():
        return FileResponse(os.path.join(paths.SETUP_PAGE, "index.html"))

    @app.get("/setup/{name}", include_in_schema=False)
    def setup_asset(name: str):
        return _file_under(paths.SETUP_PAGE, name) or JSONResponse({"error": "not found"}, status_code=404)

    dist = DIST if dist_dir is None else dist_dir

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith(("api/", "ws")):
            return JSONResponse({"error": "not found"}, status_code=404)
        if path.startswith("fonts/"):
            found = _file_under(paths.FONTS, path[len("fonts/"):])
            if found:
                return found
        index = os.path.join(dist, "index.html")
        if not os.path.isfile(index):  # not built yet: setup offers to build it
            return RedirectResponse("/setup")
        return _file_under(dist, path) or FileResponse(index)

    return app


def _file_under(folder: str, name: str):
    """The file `name` inside `folder`, or None (also for paths that try to climb out)."""
    candidate = os.path.realpath(os.path.join(folder, name))
    if name and candidate.startswith(os.path.realpath(folder) + os.sep) and os.path.isfile(candidate):
        return FileResponse(candidate)
    return None


def serve(open_browser: bool = True) -> None:
    import socket
    import webbrowser

    import uvicorn

    os.chdir(ROOT)  # Spotify's token cache lives next to the code
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    url = f"http://127.0.0.1:{PORT}"
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            print(f"\n  Smarter Shuffle is already running: {url}\n")
            if open_browser:
                webbrowser.open(url)
            return
    engine = Engine()
    logging.getLogger().addHandler(_Forward(engine))
    now = setup_state.read_state()
    if now["ready"]:
        threading.Thread(target=engine.rebuild_and_reconnect, daemon=True).start()
    else:
        engine.log_line(f"Finish setting up at {url}/setup")
    page = url if now["ready"] and now["ui_built"] else f"{url}/setup"
    print(f"\n  Smarter Shuffle is running:  {page}\n  Keep this window open. Ctrl+C stops it.\n",
          flush=True)
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(page)).start()
    uvicorn.run(create_app(engine), host="127.0.0.1", port=PORT, log_level="warning")
