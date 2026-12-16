"""Modal serverless deployment with CPU/GPU split, Volume cache, and 1-min Cron watcher.

Architecture:
1. Lightweight CPU Cron (`check_spotify_watcher`, 0.25 CPU / 512 MB RAM, every 1 min):
   Polls Spotify `is_playing`. When music starts, spawns `run_active_poller`
   (Spotify natively handles Song #1 while the brain wakes up).
2. Lightweight CPU Active Poller (`run_active_poller`, 0.25 CPU / 512 MB RAM):
   Polls Spotify every 5s, grades skips/replays, calls the remote extractor ONLY
   for uncached tracks, queues the next song, and shuts down after
   `idle_shutdown_minutes` of paused playback so it scales back to zero.
3. On-Demand Heavy Extractor (`GpuAudioExtractor` on T4 / `CpuAudioExtractor` on 4 vCPU):
   Loads enabled models from `config.yaml` with memory snapshots + 60s scaledown,
   fetches 30s preview via Deezer -> iTunes (never yt-dlp in datacenter), extracts
   features, saves into the Modal Volume SQLite DB, and goes straight back to sleep.

Set up and deploy (guided, safe to re-run):
    python start.py   (choose "In the cloud" on the setup page)
"""

from __future__ import annotations

import logging
import os
import sys
import time

import modal

# In Modal containers the project is mounted at /root/app, not next to this file.
APP_DIR = "/root/app" if os.path.isdir("/root/app") else os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, APP_DIR)

from shuffle.config import load_config

# Never upload secrets, tokens, local data, or build output into the image.
IGNORE = [
    ".env*", ".cache*", "spotify-algo-config.json", "*.db", "*.pkl", "galaxy.json",
    ".git", ".worktrees", "frontend", "build", "dist", ".venv", "venv",
    "**/__pycache__",
]

log = logging.getLogger(__name__)

CFG = load_config(os.path.join(APP_DIR, "config.yaml"))
VOLUME_MOUNT = "/cache"
DB_PATH = f"{VOLUME_MOUNT}/store.db"
HF_CACHE = f"{VOLUME_MOUNT}/hf"

app = modal.App(CFG.modal.app_name)
volume = modal.Volume.from_name(CFG.modal.volume_name, create_if_missing=True)
spotify_secret = modal.Secret.from_name("spotify-algo-secrets")

# Lightweight CPU image for the 1-min cron watcher and active Spotify poller.
cpu_poller_image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("spotipy", "ytmusicapi", "requests", "numpy", "pyyaml")
    .add_local_dir(APP_DIR, remote_path="/root/app", ignore=IGNORE)
)

# Heavier extractor image (CPU-only lean mode OR T4 GPU overkill mode).
extractor_packages = [
    "requests", "numpy", "pyyaml", "librosa", "soundfile",
    "torch", "transformers", "accelerate", "umap-learn",
]
if CFG.pipeline.mulan:
    extractor_packages.append("muq")
if CFG.pipeline.flamingo:
    extractor_packages.append("bitsandbytes")
if CFG.pipeline.demucs:
    extractor_packages.append("demucs")

extractor_image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("ffmpeg")
    .pip_install(*extractor_packages)
    .env({"HF_HOME": HF_CACHE, "TORCH_HOME": f"{VOLUME_MOUNT}/torch"})
    .add_local_dir(APP_DIR, remote_path="/root/app", ignore=IGNORE)
)


def _build_modal_spotify():
    """Build a non-interactive Spotify client from Modal secret env vars."""
    import spotipy
    from spotipy.oauth2 import SpotifyOAuth, SpotifyPKCE

    kwargs = dict(
        client_id=os.environ["SPOTIFY_CLIENT_ID"],
        redirect_uri=os.environ.get("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback"),
        scope=("user-read-playback-state user-modify-playback-state playlist-modify-public "
               "playlist-modify-private user-library-read"),
        cache_path=f"{VOLUME_MOUNT}/.spotify_cache",
    )
    secret = os.environ.get("SPOTIFY_CLIENT_SECRET")
    oauth = SpotifyOAuth(client_secret=secret, **kwargs) if secret else SpotifyPKCE(**kwargs)
    refresh_token = os.environ.get("SPOTIFY_REFRESH_TOKEN")
    if refresh_token:
        token_info = oauth.refresh_access_token(refresh_token)
        return spotipy.Spotify(auth=token_info["access_token"])
    return spotipy.Spotify(auth_manager=oauth)


@app.cls(
    image=extractor_image,
    gpu=CFG.modal.gpu if CFG.needs_gpu else None,
    cpu=CFG.modal.cpu_cores,
    memory=8192 if CFG.needs_gpu else 4096,
    volumes={VOLUME_MOUNT: volume},
    scaledown_window=CFG.modal.scaledown_window,
    enable_memory_snapshot=True,
    timeout=180,
)
class AudioExtractorWorker:
    """On-demand extractor: wakes only for uncached tracks, then scales back to zero."""

    @modal.enter(snap=True)
    def load_models(self):
        import sys
        if "/root/app" not in sys.path:
            sys.path.insert(0, "/root/app")
        from shuffle.config import load_config as _load
        from shuffle.audio.extractors.base import ExtractionPipeline

        self.cfg = _load("/root/app/config.yaml")
        self.pipeline = ExtractionPipeline(self.cfg)
        # Pre-warm the core embedder before memory snapshot is taken.
        mulan = self.pipeline.get_mulan()
        if mulan is not None:
            mulan._ensure_loaded()

    @modal.method()
    def extract_track(self, title: str, artist: str, meta: dict | None = None) -> dict:
        import sys
        if "/root/app" not in sys.path:
            sys.path.insert(0, "/root/app")
        from shuffle.audio import audio_fetch
        from shuffle import store

        cache_key = f"{artist} - {title}"
        volume.reload()
        cached = store.get_track_features(DB_PATH, cache_key)
        if cached is not None and cached.get("master_vec") is not None:
            return cached

        # Datacenter-proof chain only: Deezer -> iTunes (allow_ytdlp=False on cloud).
        audio_path, source = audio_fetch.fetch_preview(title, artist, allow_ytdlp=False)
        try:
            full_meta = {"title": title, "artist": artist, **(meta or {}), "preview_source": source}
            features = self.pipeline.run(audio_path, full_meta)
        finally:
            if audio_path and os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except Exception:
                    pass

        store.init_db(DB_PATH)
        store.put_track_features(DB_PATH, cache_key, features)
        volume.commit()
        return features

    @modal.method()
    def embed_text(self, text: str) -> list[float] | None:
        mulan = self.pipeline.get_mulan()
        if mulan is None:
            return None
        return mulan.embed_text(text)


@app.function(
    image=cpu_poller_image,
    cpu=0.25,
    memory=512,
    volumes={VOLUME_MOUNT: volume},
    secrets=[spotify_secret],
    timeout=3600,
    max_containers=1,
)
def run_active_poller():
    """Lightweight CPU active poller. Scales to zero after idle_shutdown_minutes."""
    import sys
    if "/root/app" not in sys.path:
        sys.path.insert(0, "/root/app")
    from shuffle.engine import daemon
    from shuffle.engine import explain
    from shuffle.engine import runner as main_mod
    from shuffle.engine import pipeline as pipe_mod
    from shuffle import store

    volume.reload()
    store.init_db(DB_PATH)
    sp = _build_modal_spotify()
    seed_id = os.environ.get("SEED_PLAYLIST_ID", "")
    if not seed_id:
        log.warning("SEED_PLAYLIST_ID not set; exiting active poller.")
        return

    known = main_mod.known_songs(sp, seed_id)
    og = known["seed_ids"][:50]

    meta = main_mod._meta_fn(sp)
    worker = AudioExtractorWorker()

    # Override pipeline's feature extraction to call the on-demand Modal worker on cache miss.
    def remote_extract(title: str, artist: str) -> dict | None:
        return worker.extract_track.remote(title, artist)

    idle_limit_s = CFG.modal.idle_shutdown_minutes * 60
    last_playing_at = time.monotonic()

    class _IdleGuard:
        def is_set(self) -> bool:
            return (time.monotonic() - last_playing_at) >= idle_limit_s

    orig_current_playback = sp.current_playback

    def _tracked_playback():
        nonlocal last_playing_at
        pb = orig_current_playback()
        if pb and pb.get("is_playing"):
            last_playing_at = time.monotonic()
        return pb

    sp.current_playback = _tracked_playback

    def queue_fn(prev_id, reward):
        seeds = main_mod.select_seeds(prev_id, reward, DB_PATH, og)
        reason = pipe_mod.queue_next(
            sp, DB_PATH, seeds, og, meta, extract_fn=remote_extract, known=known
        )
        volume.commit()
        return reason

    def desc_fn(reason):
        try:
            text = explain.to_playlist_desc(reason)[:300]
            sp.playlist_change_details(seed_id, description=text)
            return text
        except Exception:
            return ""

    daemon.poll_loop(
        sp,
        seed_id,
        db_path=DB_PATH,
        queue_fn=queue_fn,
        desc_fn=desc_fn,
        interval=5,
        stop_event=_IdleGuard(),
    )
    volume.commit()


@app.function(
    image=cpu_poller_image,
    cpu=0.25,
    memory=512,
    volumes={VOLUME_MOUNT: volume},
    secrets=[spotify_secret],
    schedule=modal.Period(minutes=1),
    timeout=30,
)
def check_spotify_watcher():
    """$0.00-ish 1-minute cron: wakes run_active_poller when Spotify starts playing."""
    sp = _build_modal_spotify()
    pb = sp.current_playback()
    if pb and pb.get("is_playing"):
        # One poller at a time: extra spawns would queue up and each bill idle minutes.
        stats = run_active_poller.get_current_stats()
        if not stats.backlog and not stats.num_total_runners:
            run_active_poller.spawn()
