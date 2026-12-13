"""Modal serverless deployment: two-speed Spotify watcher + on-demand GPU analyzer.

Architecture:
- Watcher Cron (CPU, 1-min period): checks Spotify playback. When is_playing is True,
  wakes the active poller so native Spotify handles Song #1 while Modal warms up.
- Active Poller (CPU, scaledown_window=60): polls every 5-10s during active listening,
  grades skips/replays into SQLite on the Modal Volume, and queues the next track.
- Heavy Analyzer (GPU T4, scaledown_window=60): only wakes when an uncached track
  needs Music Flamingo / HTDemucs / MuQ-MuLan extraction, saves to Volume, sleeps.
"""

import os

try:
    import modal
except ImportError:  # Allow importing module locally without modal installed
    modal = None


VOLUME_DIR = "/data"
DB_PATH = f"{VOLUME_DIR}/store.db"
GALAXY_PATH = f"{VOLUME_DIR}/galaxy.json"
UMAP_PATH = f"{VOLUME_DIR}/umap_model.pkl"

if modal is not None:
    app = modal.App("spotify-galaxy-recommender")
    vol = modal.Volume.from_name("spotify-galaxy-vol", create_if_missing=True)

    cpu_image = (
        modal.Image.debian_slim(python_version="3.11")
        .pip_install(
            "spotipy",
            "ytmusicapi",
            "requests",
            "numpy",
            "pyyaml",
            "umap-learn",
            "librosa",
        )
        .add_local_dir(".", remote_path="/app", ignore=["frontend", "tests", ".git", "__pycache__"])
    )

    gpu_image = (
        modal.Image.debian_slim(python_version="3.11")
        .apt_install("ffmpeg")
        .pip_install(
            "torch",
            "torchaudio",
            "transformers",
            "accelerate",
            "bitsandbytes",
            "muq",
            "demucs",
            "librosa",
            "requests",
            "numpy",
            "pyyaml",
            "umap-learn",
            "spotipy",
            "ytmusicapi",
        )
        .add_local_dir(".", remote_path="/app", ignore=["frontend", "tests", ".git", "__pycache__"])
    )

    spotify_secret = modal.Secret.from_name("spotify-algo-secrets")

    @app.function(
        image=gpu_image,
        gpu="T4",
        scaledown_window=60,
        volumes={VOLUME_DIR: vol},
        secrets=[spotify_secret],
        timeout=300,
    )
    def analyze_track_remote(track_id: str, title: str, artist: str, force: bool = False):
        import sys

        sys.path.insert(0, "/app")
        import analyzer
        import config as cfg_mod

        cfg = cfg_mod.load_config("/app/config.yaml")
        cfg.runtime = "modal"
        cfg.audio.allow_yt_dlp = False
        res = analyzer.analyze_track(
            track_id=track_id,
            title=title,
            artist=artist,
            db_path=DB_PATH,
            cfg=cfg,
            umap_path=UMAP_PATH,
            force=force,
        )
        vol.commit()
        return res

    @app.function(
        image=cpu_image,
        scaledown_window=60,
        volumes={VOLUME_DIR: vol},
        secrets=[spotify_secret],
        timeout=900,
    )
    def active_session_poller(seed_playlist_id: str = ""):
        import sys
        import time

        sys.path.insert(0, "/app")
        import daemon
        import explain
        import main as main_mod
        import pipeline
        import store

        sp = main_mod.build_spotify()
        if sp is None:
            return "spotify_not_configured"
        seed_id = seed_playlist_id or os.environ.get("SEED_PLAYLIST_ID", "")
        if not seed_id:
            return "missing_seed_playlist_id"

        store.init_db(DB_PATH)
        try:
            items = (sp.playlist_items(seed_id, limit=50) or {}).get("items", [])
            og = [
                it["track"]["id"]
                for it in items
                if isinstance(it, dict) and it.get("track") and it["track"].get("id")
            ]
        except Exception:
            og = []

        meta = main_mod._meta_fn(sp)

        def queue_fn(prev_id, reward):
            # Ensure prev_id is analyzed on-demand in GPU worker if uncached
            cached = store.get_track_features(DB_PATH, prev_id)
            if not cached or not cached.get("master_vec"):
                m = meta(prev_id)
                try:
                    analyze_track_remote.spawn(prev_id, m.get("title", ""), m.get("artist", ""))
                except Exception:
                    pass
            seeds = [prev_id] + [o for o in og[:2] if o != prev_id]
            return pipeline.queue_next(sp, DB_PATH, seeds, og, meta)

        def desc_fn(reason):
            try:
                text = explain.to_playlist_desc(reason)[:300]
                sp.playlist_change_details(seed_id, description=text)
                return text
            except Exception:
                return ""

        # Run bounded active window; watcher cron will re-trigger if still playing
        daemon.poll_loop(
            sp,
            seed_id,
            db_path=DB_PATH,
            queue_fn=queue_fn,
            desc_fn=desc_fn,
            interval=5,
            max_iters=120,
        )
        vol.commit()
        return "session_window_complete"

    @app.function(
        image=cpu_image,
        schedule=modal.Period(minutes=1),
        secrets=[spotify_secret],
        timeout=60,
    )
    def watcher_cron():
        """Sleepy 1-min watcher: wakes active_session_poller when Spotify plays."""
        import sys

        sys.path.insert(0, "/app")
        import main as main_mod

        sp = main_mod.build_spotify()
        if sp is None:
            return "no_spotify"
        try:
            cur = sp.current_playback()
        except Exception:
            return "spotify_error"
        if cur and cur.get("is_playing"):
            active_session_poller.spawn(os.environ.get("SEED_PLAYLIST_ID", ""))
            return "woke_poller"
        return "idle"
