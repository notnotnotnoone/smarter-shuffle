"""Tests for the modular local/Modal stack, extractors, Vibe Axes, and self-healing reranker."""

import math


def test_config_loads_fuse_box_and_env_override(tmp_path, monkeypatch):
    from shuffle.config import load_config

    p = tmp_path / "config.yaml"
    p.write_text(
        "runtime: local\n"
        "pipeline:\n"
        "  mulan: true\n"
        "  flamingo: true\n"
        "  demucs: false\n"
        "  dsp: true\n"
        "modal:\n"
        "  gpu: T4\n"
        "  scaledown_window: 45\n",
        encoding="utf-8",
    )
    cfg = load_config(str(p))
    assert cfg.runtime == "local"
    assert cfg.pipeline.flamingo is True
    assert cfg.pipeline.demucs is False
    assert cfg.needs_gpu is True
    assert cfg.modal.scaledown_window == 45

    monkeypatch.setenv("SPOTIFY_ALGO_RUNTIME", "modal")
    cfg2 = load_config(str(p))
    assert cfg2.runtime == "modal"


def test_device_loader_returns_valid_spec():
    from shuffle.audio.device_loader import detect_device

    spec = detect_device(prefer_4bit=True, max_cpu_threads=4)
    assert spec.device in ("cuda", "mps", "cpu")
    assert spec.dtype_name in ("float16", "float32")
    assert 1 <= spec.cpu_threads <= 4
    if spec.device != "cuda":
        assert spec.use_4bit is False


def test_audio_fetch_deezer_to_itunes_fallback_and_cloud_guard(monkeypatch, tmp_path):
    from shuffle.audio import audio_fetch

    itunes_file = str(tmp_path / "itunes.m4a")
    (tmp_path / "itunes.m4a").write_bytes(b"fake-m4a")
    ytdlp_called = []

    monkeypatch.setattr(audio_fetch, "fetch_deezer_preview", lambda t, a: None)
    monkeypatch.setattr(audio_fetch, "fetch_itunes_preview", lambda t, a: itunes_file)
    monkeypatch.setattr(audio_fetch, "fetch_ytdlp_local", lambda yid: ytdlp_called.append(yid) or "x")

    path, src = audio_fetch.fetch_preview("Song", "Artist", yt_id="abc", allow_ytdlp=False)
    assert path == itunes_file and src == "itunes"
    assert ytdlp_called == []

    # When both Deezer and iTunes miss and allow_ytdlp=False (cloud), yt-dlp must NOT run.
    monkeypatch.setattr(audio_fetch, "fetch_itunes_preview", lambda t, a: None)
    path2, src2 = audio_fetch.fetch_preview("Song", "Artist", yt_id="abc", allow_ytdlp=False)
    assert path2 is None and src2 is None
    assert ytdlp_called == []


def test_blend_master_vector_75_25_normalized():
    from shuffle.audio.extractors.base import blend_master_vector

    blended = blend_master_vector([1.0, 0.0], [0.0, 1.0], audio_weight=0.75)
    assert blended is not None
    norm = math.sqrt(sum(x * x for x in blended))
    assert abs(norm - 1.0) < 1e-6
    assert blended[0] > blended[1]  # 75% audio dominates 25% critic text

    audio_only = blend_master_vector([3.0, 4.0], None)
    assert abs(audio_only[0] - 0.6) < 1e-6 and abs(audio_only[1] - 0.8) < 1e-6


def test_parse_critic_json_handles_fences_and_cot():
    from shuffle.audio.extractors.flamingo import parse_critic_json

    raw = (
        "Let me analyze the beat and reverb...\n"
        "```json\n"
        '{"subgenre": "phonk", "edit_potential_score": 9, "vibe_summary": "Heavy distorted 808s."}\n'
        "```"
    )
    parsed = parse_critic_json(raw)
    assert parsed["subgenre"] == "phonk"
    assert parsed["edit_potential_score"] == 9


def test_dsp_key_estimation():
    from shuffle.audio.extractors.dsp import estimate_key_from_chroma

    # Strong C, E, G energy -> C major
    chroma = [1.0, 0.0, 0.1, 0.0, 0.9, 0.1, 0.0, 0.95, 0.0, 0.1, 0.0, 0.1]
    assert estimate_key_from_chroma(chroma) == "C major"


def test_tiktok_canary_counts_slowed_knockoffs(monkeypatch):
    import requests
    from shuffle.audio.extractors.tiktok_canary import check_deezer_slowed_canary

    class FakeResp:
        status_code = 200

        def json(self):
            return {
                "data": [
                    {"id": 1, "title": "Memory Reboot (Slowed + Reverb)"},
                    {"id": 2, "title": "Memory Reboot (Ultra Slowed)"},
                    {"id": 3, "title": "Memory Reboot (Sped Up)"},
                    {"id": 4, "title": "Memory Reboot"},  # original, not knockoff
                ]
            }

    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResp())
    out = check_deezer_slowed_canary("Memory Reboot", "VOJ")
    assert out["slowed_count"] == 3
    assert out["canary_score"] == 0.75


def test_vibe_axes_compute_and_score():
    from shuffle.audio.vibe_axes import compute_axis, score_active_axes, score_on_axis

    axis = compute_axis([[1.0, 0.0], [0.9, 0.1]], [[-1.0, 0.0], [-0.9, -0.1]])
    assert axis is not None
    assert score_on_axis([1.0, 0.0], axis) > 0.95
    assert score_on_axis([-1.0, 0.0], axis) < -0.95

    s_pos = score_active_axes([1.0, 0.0], {"tiktok_edits": axis}, {"tiktok_edits": 1.0})
    s_neg = score_active_axes([1.0, 0.0], {"tiktok_edits": axis}, {"tiktok_edits": -1.0})
    assert s_pos > 0.95 and s_neg < 0.05


def test_self_healing_reranker_renormalizes_missing_modules():
    from shuffle.engine.brain import dsp_flow_score, rerank_candidate, stem_similarity

    weights = {
        "galaxy_proximity": 0.45,
        "stem_match": 0.20,
        "dsp_flow": 0.15,
        "vibe_axis": 0.20,
    }
    # When demucs, dsp, and vibe_axis are toggled off (None), 100% weight collapses to galaxy_proximity.
    score_only_galaxy = rerank_candidate(
        {"galaxy_proximity": 0.8, "stem_match": None, "dsp_flow": None, "vibe_axis": None},
        weights,
    )
    assert abs(score_only_galaxy - 0.8) < 1e-6

    # DSP double-time BPM match (70 BPM <-> 140 BPM) should score high.
    flow = dsp_flow_score({"bpm": 70.0, "musical_key": "C minor"}, {"bpm": 140.0, "musical_key": "C minor"})
    assert flow is not None and flow > 0.95

    # Stem similarity across matching drums/bass.
    stems = stem_similarity({"drums": [1.0, 0.0], "bass": [0.0, 1.0]}, {"drums": [1.0, 0.0], "bass": [0.0, 1.0]})
    assert stems is not None and abs(stems - 1.0) < 1e-6


def test_store_track_features_and_vibe_axes_roundtrip(tmp_path):
    from shuffle import store

    db = str(tmp_path / "feat.db")
    store.init_db(db)
    feat = {
        "master_vec": [0.5, 0.5],
        "stems": {"drums": [1.0, 0.0]},
        "dsp": {"bpm": 128.0, "musical_key": "A minor"},
        "critic": {"subgenre": "synthwave"},
        "canary": {"slowed_count": 2, "canary_score": 0.5},
    }
    store.put_track_features(db, "Artist - Song", feat)
    got = store.get_track_features(db, "Artist - Song")
    assert got == feat
    # Also syncs lightweight embeddings cache.
    assert store.get_embedding(db, "Artist - Song") == [0.5, 0.5]

    store.put_vibe_axis(db, "tiktok_edits", [1.0, 0.0], ["s1"], ["n1"])
    axes = store.get_vibe_axes(db)
    assert axes == {"tiktok_edits": [1.0, 0.0]}


def test_galaxy_persistent_transform_without_refitting(tmp_path, monkeypatch):
    from shuffle.galaxy import projection as galaxy

    # Force fast PCA path (no slow UMAP JIT compile in unit test)
    import builtins
    real_import = builtins.__import__

    def fake_import(name, *a, **kw):
        if name == "umap":
            raise ImportError("skip umap in unit test")
        return real_import(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    out_json = str(tmp_path / "galaxy.json")
    model_pkl = str(tmp_path / "model.pkl")
    tracks = [
        {"id": "1", "title": "A", "artist": "X", "vector": [1.0, 0.0, 0.0, 0.0]},
        {"id": "2", "title": "B", "artist": "Y", "vector": [0.0, 1.0, 0.0, 0.0]},
        {"id": "3", "title": "C", "artist": "Z", "vector": [0.0, 0.0, 1.0, 0.0]},
    ]
    galaxy.dump_vectors(tracks, path=out_json, model_path=model_pkl)
    pt = galaxy.transform_new_track([0.5, 0.5, 0.0, 0.0], model_pkl)
    assert pt is not None and len(pt) == 3


def test_pipeline_queue_next_with_modular_extract_fn(tmp_path):
    from shuffle.engine import pipeline
    from shuffle import store

    db = str(tmp_path / "mod.db")
    store.init_db(db)
    store.log_play(db, "seed1", None, 200000, 2.5)
    store.put_vibe_axis(db, "tiktok_edits", [1.0, 0.0, 0.0, 0.0])

    features_by_title = {
        "Title seed1": {
            "master_vec": [1.0, 0.0, 0.0, 0.0],
            "dsp": {"bpm": 120.0, "musical_key": "C minor"},
        },
        "Edit Banger": {
            "master_vec": [0.98, 0.02, 0.0, 0.0],
            "dsp": {"bpm": 122.0, "musical_key": "C minor"},
            "canary": {"slowed_count": 4, "canary_score": 1.0},
        },
        "Slow Ballad": {
            "master_vec": [0.0, 1.0, 0.0, 0.0],
            "dsp": {"bpm": 68.0, "musical_key": "F major"},
            "canary": {"slowed_count": 0, "canary_score": 0.0},
        },
    }

    queued = []

    class FakeSp:
        def search(self, q="", **kw):
            name = "Edit Banger" if "Edit Banger" in q else "Slow Ballad"
            return {"tracks": {"items": [{
                "id": "sp1", "uri": f"spotify:track:{name}",
                "name": name, "artists": [{"name": "A"}],
            }]}}

        def add_to_queue(self, uri):
            queued.append(uri)

    cands = [
        {"yt_id": "v_slow", "title": "Slow Ballad", "artist": "B"},
        {"yt_id": "v_edit", "title": "Edit Banger", "artist": "A"},
    ]
    reason = pipeline.queue_next(
        FakeSp(),
        db,
        ["seed1"],
        ["seed1"],
        lambda tid: {"title": f"Title {tid}", "artist": "SeedArt"},
        cand_fn=lambda seeds: cands,
        extract_fn=lambda title, artist: features_by_title.get(title),
        vibe_sliders={"tiktok_edits": 1.0},
    )
    assert queued == ["spotify:track:Edit Banger"]
    assert reason["track"] == "Edit Banger"
