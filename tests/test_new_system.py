"""Unit tests for the modular audio-forensics & Modal/local architecture."""

import json
import os
from unittest.mock import patch

import analyzer
import audio_fetcher
import brain
import config as cfg_mod
import device_loader
from extractors import MulanExtractor, build_extractors, run_extractors
from extractors.flamingo import parse_critic_json
import galaxy
import store
import vibe_axes


def test_config_loads_and_modal_disables_ytdlp(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(
        "runtime: modal\n"
        "pipeline:\n"
        "  mulan: true\n"
        "  flamingo: true\n"
        "  demucs: false\n"
        "audio:\n"
        "  allow_yt_dlp: true\n",
        encoding="utf-8",
    )
    cfg = cfg_mod.load_config(str(p))
    assert cfg.runtime == "modal"
    assert cfg.pipeline.flamingo is True
    assert cfg.pipeline.demucs is False
    # Datacenter safety: modal runtime must force allow_yt_dlp=False
    assert cfg.audio.allow_yt_dlp is False


def test_device_loader_never_uses_bnb_on_cpu_or_mps():
    assert device_loader.get_quantization_config("cpu") is None
    assert device_loader.get_quantization_config("mps") is None
    assert device_loader.configure_cpu_threads(2) == 2


def test_audio_fetcher_falls_back_deezer_to_itunes(tmp_path):
    fake_file = str(tmp_path / "preview.m4a")
    with open(fake_file, "wb") as f:
        f.write(b"audio")
    with patch("audio_fetcher.fetch_deezer_preview", return_value=None), \
         patch("audio_fetcher.fetch_itunes_preview", return_value=fake_file):
        path, src = audio_fetcher.fetch_preview("Song", "Artist")
    assert path == fake_file
    assert src == "itunes"


def test_parse_critic_json_tolerates_markdown_fences():
    raw = "```json\n{\"genre\": \"phonk\", \"edit_potential_score\": 9}\n```"
    parsed = parse_critic_json(raw)
    assert parsed["genre"] == "phonk"
    assert parsed["edit_potential_score"] == 9
    assert parse_critic_json("not json at all") == {}


def test_master_vector_blending_and_umap_transform(tmp_path):
    a = [1.0, 0.0, 0.0, 0.0]
    t = [0.0, 1.0, 0.0, 0.0]
    mv = galaxy.blend_master_vector(a, t, audio_weight=0.75, text_weight=0.25)
    assert len(mv) == 4
    assert mv[0] > mv[1]
    assert abs(sum(x * x for x in mv) - 1.0) < 1e-6

    tracks = [
        {"id": f"t{i}", "title": f"Song {i}", "artist": "Art", "master_vec": [float(i), float(i % 3), 1.0, 0.5]}
        for i in range(6)
    ]
    gpath = str(tmp_path / "galaxy.json")
    upath = str(tmp_path / "umap_model.pkl")
    out = galaxy.fit_and_save_galaxy(tracks, galaxy_path=gpath, umap_path=upath)
    assert len(out) == 6
    assert os.path.exists(gpath)
    if os.path.exists(upath):
        pt = galaxy.project_new_track([1.0, 1.0, 1.0, 0.5], umap_path=upath)
        assert pt is not None and len(pt) == 3


def test_vibe_axes_compute_and_score():
    pos = [[1.0, 0.0, 0.0], [0.8, 0.2, 0.0]]
    neg = [[0.0, 1.0, 0.0]]
    axis = vibe_axes.compute_vibe_axis(pos, neg)
    assert len(axis) == 3
    assert vibe_axes.score_vibe_axis([1.0, 0.0, 0.0], axis) > vibe_axes.score_vibe_axis([0.0, 1.0, 0.0], axis)


def test_self_healing_reranker_renormalizes_when_modules_disabled():
    cands = [
        {
            "track_id": "a",
            "master_vec": [1.0, 0.0, 0.0],
            "dsp": {"bpm": 120.0, "key": "C"},
        },
        {
            "track_id": "b",
            "master_vec": [0.2, 0.9, 0.0],
            "dsp": {"bpm": 170.0, "key": "F#"},
        },
    ]
    # Only mulan enabled (demucs, dsp, vibe_axes, tiktok_canary all off)
    cfg = cfg_mod.PipelineConfig(mulan=True, flamingo=False, demucs=False, dsp=False, tiktok_canary=False, vibe_axes=False)
    ranked = brain.rerank_candidates(cands, [1.0, 0.0, 0.0], pipeline_cfg=cfg)
    assert ranked[0]["track_id"] == "a"
    assert ranked[0]["_weights_used"] == {"galaxy_proximity": 1.0}
    assert abs(ranked[0]["score"] - 1.0) < 1e-6


def test_store_track_features_and_vibe_axes_roundtrip(tmp_path):
    db = str(tmp_path / "test.db")
    store.init_db(db)
    store.upsert_track_features(
        db,
        track_id="sp1",
        title="After Dark",
        artist="Mr.Kitty",
        master_vec=[0.1, 0.2, 0.3],
        dsp={"bpm": 140.0, "key": "A", "loudness_db": -8.5},
        tiktok_canary={"slowed_count": 4, "sped_up_count": 3, "canary_score": 1.0},
    )
    row = store.get_track_features(db, "sp1")
    assert row is not None
    assert row["title"] == "After Dark"
    assert row["dsp"]["bpm"] == 140.0
    assert row["tiktok_canary"]["canary_score"] == 1.0

    store.save_vibe_axis(db, "tiktok_edits", [0.5, 0.5, 0.0], pos_ids=["sp1"])
    ax = store.get_vibe_axis(db, "tiktok_edits")
    assert ax is not None and ax["name"] == "tiktok_edits"


def test_analyzer_end_to_end_with_stub_audio(tmp_path):
    db = str(tmp_path / "analyzer.db")
    audio_file = str(tmp_path / "clip.mp3")
    with open(audio_file, "wb") as f:
        f.write(b"fake-mp3-bytes-for-deterministic-hash")

    cfg = cfg_mod.AppConfig()
    cfg.pipeline.flamingo = False
    cfg.pipeline.demucs = False
    cfg.pipeline.dsp = False
    cfg.pipeline.tiktok_canary = False

    with patch("audio_fetcher.fetch_preview", return_value=(audio_file, "deezer")):
        res = analyzer.analyze_track("t1", "Memory Reboot", "VØJ", db_path=db, cfg=cfg, umap_path=None)

    assert res is not None
    assert res["master_vec"] is not None
    assert len(res["master_vec"]) == 512
