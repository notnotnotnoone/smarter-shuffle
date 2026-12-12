import random


def _vec(seed, n=128):
    return [random.Random(f"{seed}-{i}").uniform(-1, 1) for i in range(n)]


def _seed_db(path):
    import store
    store.init_db(path)
    store.log_play(path, "liked1", None, 200000, 1.0)
    store.log_play(path, "liked2", None, 200000, 2.5)
    store.log_play(path, "hated1", 5000, 200000, -1.0)


def _meta(tid):
    return {"title": f"Title {tid}", "artist": f"Artist {tid}"}


def test_build_taste_shapes_and_fallback(monkeypatch, tmp_path):
    import embed
    import pipeline

    db = str(tmp_path / "t.db")
    _seed_db(db)
    monkeypatch.setattr(embed, "get_vector", lambda t, a: _vec(t))
    s, l, o = pipeline.build_taste(db, ["liked1"], _meta)
    assert len(s) == len(l) == len(o) == 128
    assert any(v != 0.0 for v in s)

    s2, l2, o2 = pipeline.build_taste(str(tmp_path / "empty.db"), [], _meta)
    assert s2 == [0.0] * 128 and l2 == [0.0] * 128 and o2 == [0.0] * 128


def test_rank_and_pick_returns_pick_and_reason(monkeypatch):
    import embed
    import pipeline

    monkeypatch.setattr(embed, "get_vector", lambda t, a: _vec(t))
    cands = [{"yt_id": f"v{i}", "title": f"Song {i}", "artist": "A"} for i in range(6)]
    pick, reason = pipeline.rank_and_pick(cands, _vec("session"), None)
    assert pick["yt_id"] in {c["yt_id"] for c in cands}
    assert set(reason) == {"track", "top_pos", "yt_source", "wildcard", "score"}


def test_rank_empty_returns_none_none():
    import pipeline
    assert pipeline.rank_and_pick([], [0.0] * 128, None) == (None, None)


def test_queue_next_queues_and_reasons(monkeypatch, tmp_path):
    import embed
    import pipeline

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
    import pipeline

    class Bad:
        def __getattr__(self, _):
            raise RuntimeError("down")

    assert pipeline.queue_next(Bad(), ":bad:", [], [], lambda t: {}) is None
