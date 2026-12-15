"""Runtime dispatcher: routes feature extraction to local laptop or Modal cloud.

Reads `runtime: local | modal` from config.yaml so the rest of the codebase
(daemon, pipeline, SQLite store, 3D galaxy) doesn't care where models run.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from shuffle.audio import audio_fetch
from shuffle.config import AppConfig, load_config
from shuffle import store

log = logging.getLogger(__name__)

_LOCAL_PIPELINE = None


def _get_local_pipeline(cfg: AppConfig):
    global _LOCAL_PIPELINE
    if _LOCAL_PIPELINE is None:
        from shuffle.audio.extractors.base import ExtractionPipeline
        _LOCAL_PIPELINE = ExtractionPipeline(cfg)
    return _LOCAL_PIPELINE


def extract_track(
    title: str,
    artist: str,
    *,
    db_path: str | None = None,
    cfg: AppConfig | None = None,
    yt_id: str | None = None,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Fetch + extract track features via SQLite cache -> local or Modal runtime."""
    cfg = cfg or load_config()
    cache_key = f"{artist} - {title}"

    if db_path:
        cached = store.get_track_features(db_path, cache_key)
        if cached is not None and cached.get("master_vec") is not None:
            return cached

    if cfg.runtime == "modal":
        try:
            import modal  # type: ignore

            cls = modal.Cls.from_name(cfg.modal.app_name, "AudioExtractorWorker")
            features = cls().extract_track.remote(title, artist, meta or {})
            if features and db_path:
                store.put_track_features(db_path, cache_key, features)
            return features
        except Exception as exc:
            log.warning("Modal remote extract failed (%s); falling back to local", exc)

    # Local runtime (allows optional yt-dlp fallback only on home machine).
    audio_path, source = audio_fetch.fetch_preview(
        title, artist, yt_id=yt_id, allow_ytdlp=(cfg.runtime == "local")
    )
    try:
        pipe = _get_local_pipeline(cfg)
        full_meta = {"title": title, "artist": artist, **(meta or {}), "preview_source": source}
        features = pipe.run(audio_path, full_meta)
    finally:
        if audio_path and os.path.exists(audio_path):
            try:
                os.remove(audio_path)
            except Exception:
                pass

    # 128-d means no audio model ran (random stand-in): don't keep it.
    if features and db_path and len(features.get("master_vec") or []) != 128:
        store.put_track_features(db_path, cache_key, features)
    return features
