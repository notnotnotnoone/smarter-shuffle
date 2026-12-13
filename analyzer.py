"""Track analyzer: fetch 30s preview -> run enabled extractors -> blend -> cache."""

import os
from typing import Any

import audio_fetcher
import config as cfg_mod
from extractors import MulanExtractor, build_extractors, run_extractors
import galaxy
import store


def analyze_track(
    track_id: str,
    title: str,
    artist: str,
    db_path: str = "store.db",
    cfg: cfg_mod.AppConfig | None = None,
    yt_id: str | None = None,
    umap_path: str | None = "umap_model.pkl",
    force: bool = False,
) -> dict[str, Any] | None:
    """Analyze a track (or return cached features from SQLite). Never raises."""
    cfg = cfg or cfg_mod.load_config()
    if not force:
        cached = store.get_track_features(db_path, track_id)
        if cached and (cached.get("master_vec") or cached.get("dsp")):
            return cached

    audio_path = None
    try:
        audio_path, _src = audio_fetcher.fetch_preview(
            title=title,
            artist=artist,
            yt_id=yt_id,
            allow_yt_dlp=cfg.audio.allow_yt_dlp and cfg.runtime == "local",
        )
        extractors = build_extractors(cfg.pipeline)
        meta = {"track_id": track_id, "title": title, "artist": artist}
        feats = run_extractors(audio_path, meta, extractors)
    except Exception:
        feats = {}
    finally:
        if audio_path and os.path.exists(audio_path):
            try:
                os.remove(audio_path)
            except Exception:
                pass

    audio_vec = feats.get("audio_vec")
    critic = feats.get("critic")
    critic_summary = feats.get("critic_summary")
    text_vec = None
    if critic_summary and cfg.pipeline.mulan:
        text_vec = MulanExtractor().embed_text(critic_summary)

    master_vec = galaxy.blend_master_vector(
        audio_vec,
        text_vec,
        audio_weight=cfg.blending.audio_weight,
        text_weight=cfg.blending.text_weight,
    )
    coords_3d = galaxy.project_new_track(master_vec, umap_path=umap_path) if (master_vec and umap_path) else None

    store.upsert_track_features(
        db_path,
        track_id=track_id,
        title=title,
        artist=artist,
        master_vec=master_vec or None,
        audio_vec=audio_vec,
        text_vec=text_vec,
        stem_vecs=feats.get("stem_vecs"),
        dsp=feats.get("dsp"),
        critic=critic,
        tiktok_canary=feats.get("tiktok_canary"),
        coords_3d=coords_3d,
    )
    return store.get_track_features(db_path, track_id)
