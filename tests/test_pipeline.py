import random


def _vec(seed, n=128):
    return [random.Random(f"{seed}-{i}").uniform(-1, 1) for i in range(n)]


def _seed_db(path):
    from shuffle import store
    store.init_db(path)
    store.log_play(path, "liked1", None, 200000, 1.0)
    store.log_play(path, "liked2", None, 200000, 2.5)
    store.log_play(path, "hated1", 5000, 200000, -1.0)


def _meta(tid):
    return {"title": f"Title {tid}", "artist": f"Artist {tid}"}


def test_build_taste_shapes_and_fallback(monkeypatch, tmp_path):
    from shuffle.audio import embed
    from shuffle.engine import pipeline

    db = str(tmp_path / "t.db")
    _seed_db(db)
    monkeypatch.setattr(embed, "get_vector", lambda t, a: _vec(t))
    s, l, o = pipeline.build_taste(db, ["liked1"], _meta)
    assert len(s) == len(l) == len(o) == 128
    assert any(v != 0.0 for v in s)

    s2, l2, o2 = pipeline.build_taste(str(tmp_path / "empty.db"), [], _meta)
    assert s2 == [0.0] * 128 and l2 == [0.0] * 128 and o2 == [0.0] * 128


def test_rank_and_pick_returns_pick_and_reason(monkeypatch):
    from shuffle.audio import embed
    from shuffle.engine import pipeline

    monkeypatch.setattr(embed, "get_vector", lambda t, a: _vec(t))
    cands = [{"yt_id": f"v{i}", "title": f"Song {i}", "artist": "A"} for i in range(6)]
    pick, reason = pipeline.rank_and_pick(cands, _vec("session"), None)
    assert pick["yt_id"] in {c["yt_id"] for c in cands}
    assert set(reason) == {"track", "top_pos", "yt_source", "wildcard", "score"}


def test_rank_empty_returns_none_none():
    from shuffle.engine import pipeline
    assert pipeline.rank_and_pick([], [0.0] * 128, None) == (None, None)


def test_queue_next_queues_and_reasons(monkeypatch, tmp_path):
    from shuffle.audio import embed
    from shuffle.engine import pipeline

    db = str(tmp_path / "t.db")
    _seed_db(db)
    monkeypatch.setattr(embed, "get_vector", lambda t, a: _vec(t))

    calls = {}

    class FakeSp:
        def search(self, **kw):
            return {"tracks": {"items": [{
                "id": "sp1", "uri": "spotify:track:sp1",
                "name": "Song 0", "artists": [{"name": "A"}]}]}}

        def add_to_queue(self, uri):
            calls["queued"] = uri

    descs = []
    cands = [{"yt_id": "v0", "title": "Song 0", "artist": "A"},
             {"yt_id": "v1", "title": "Song 1", "artist": "A"}]
    reason = pipeline.queue_next(
        FakeSp(), db, ["liked1"], ["liked1"], _meta,
        cand_fn=lambda seeds: cands, desc_fn=descs.append)
    assert calls.get("queued") == "spotify:track:sp1"
    assert set(reason) == {"track", "top_pos", "yt_source", "wildcard", "score"}
    assert descs and len(descs[0]) <= 300


def test_queue_next_never_raises():
    from shuffle.engine import pipeline

    class Bad:
        def __getattr__(self, _):
            raise RuntimeError("down")

    assert pipeline.queue_next(Bad(), ":bad:", [], [], lambda t: {}) is None


def test_sqlite_embedding_cache_avoids_repeat_embed(monkeypatch, tmp_path):
    from shuffle.audio import embed
    from shuffle.engine import pipeline

    db = str(tmp_path / "cache.db")
    _seed_db(db)
    calls = []

    def fake_vec(t, a):
        calls.append((t, a))
        return _vec(t)

    monkeypatch.setattr(embed, "get_vector", fake_vec)
    pipeline.build_taste(db, ["liked1"], _meta)
    first_count = len(calls)
    assert first_count > 0

    # Second call should hit SQLite embeddings cache with zero new embed calls.
    pipeline.build_taste(db, ["liked1"], _meta)
    assert len(calls) == first_count


def test_queue_next_filters_seen_and_uses_real_receipts(monkeypatch, tmp_path):
    from shuffle.audio import embed
    from shuffle.engine import pipeline

    db = str(tmp_path / "filter.db")
    _seed_db(db)  # liked1 (1.0), liked2 (2.5), hated1 (-1.0)
    monkeypatch.setattr(embed, "get_vector", lambda t, a: _vec(t))

    queued = []

    class FakeSp:
        def search(self, q="", **kw):
            return {"tracks": {"items": [{
                "id": "sp_fresh", "uri": "spotify:track:sp_fresh",
                "name": "Fresh Song", "artists": [{"name": "New Artist"}]}]}}

        def add_to_queue(self, uri):
            queued.append(uri)

    # First candidate is already in store.db (Title liked1 / Artist liked1); should be filtered out.
    cands = [
        {"yt_id": "v_seen", "title": "Title liked1", "artist": "Artist liked1"},
        {"yt_id": "v_fresh", "title": "Fresh Song", "artist": "New Artist"},
    ]
    reason = pipeline.queue_next(
        FakeSp(), db, ["liked1"], ["liked1"], _meta,
        cand_fn=lambda seeds: cands,
    )
    assert queued == ["spotify:track:sp_fresh"]
    assert reason["track"] == "Fresh Song"
    assert reason["top_pos"] == "Title liked2"  # highest-reward (2.5) track from history
    assert reason["yt_source"] == "Title liked1"  # actual seed track


def test_select_seeds_skips_disliked_prev(tmp_path):
    from shuffle.engine import runner as main
    db = str(tmp_path / "seeds.db")
    _seed_db(db)

    seeds_after_skip = main.select_seeds("hated1", -1.0, db, ["og1", "og2"])
    assert "hated1" not in seeds_after_skip
    assert "liked2" in seeds_after_skip

    seeds_after_like = main.select_seeds("liked1", 1.0, db, ["og1", "og2"])
    assert seeds_after_like[0] == "liked1"
