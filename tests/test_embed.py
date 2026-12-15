def test_cache_hit():
    from shuffle.audio.embed import _cache_get, _cache_put
    _cache_put("x тун", [0.1, 0.2])
    assert _cache_get("x тун") == [0.1, 0.2]


def test_embed_preview_missing_file_returns_none():
    from shuffle.audio.embed import embed_preview
    assert embed_preview("whatever-missing.mp3") is None


def test_embed_preview_real_file_returns_128d(tmp_path):
    from shuffle.audio.embed import embed_preview
    p = tmp_path / "clip.mp3"
    p.write_bytes(b"fake-audio-bytes-123")
    v = embed_preview(str(p))
    assert isinstance(v, list) and len(v) == 128
    assert any(x != 0.0 for x in v)


def test_get_vector_cache_avoids_network(monkeypatch):
    from shuffle.audio import embed as e
    e._cache_put("A - T", [0.5, 0.5])

    def boom(*a, **k):
        raise AssertionError("network should not be hit on cache hit")

    monkeypatch.setattr(e, "fetch_deezer_preview", boom)
    assert e.get_vector("T", "A") == [0.5, 0.5]


def test_get_vector_miss_no_preview_returns_none(monkeypatch):
    from shuffle.audio import embed as e
    e._CACHE.clear()
    monkeypatch.setattr(e, "fetch_deezer_preview", lambda t, a: None)
    assert e.get_vector("Nope", "Nobody") is None


def test_get_vector_miss_embeds_and_caches(monkeypatch, tmp_path):
    from shuffle.audio import embed as e
    e._CACHE.clear()
    p = tmp_path / "prev.mp3"
    p.write_bytes(b"fake")
    monkeypatch.setattr(e, "fetch_deezer_preview", lambda t, a: str(p))
    monkeypatch.setattr(e, "embed_preview", lambda path: [0.1, 0.2])
    assert e.get_vector("Song", "Artist") == [0.1, 0.2]
    assert e._cache_get("Artist - Song") == [0.1, 0.2]


def test_get_vector_deezer_exception_returns_none(monkeypatch):
    from shuffle.audio import embed as e
    e._CACHE.clear()

    def boom(*a, **k):
        raise TimeoutError("deezer down")

    monkeypatch.setattr(e, "fetch_deezer_preview", boom)
    assert e.get_vector("Song", "Artist") is None


def test_fetch_deezer_preview_network_error_returns_none(monkeypatch):
    from shuffle.audio import embed as e
    import requests

    def boom(*a, **k):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(requests, "get", boom)
    assert e.fetch_deezer_preview("Song", "Artist") is None


def test_get_vector_embed_exception_returns_none(monkeypatch, tmp_path):
    from shuffle.audio import embed as e
    e._CACHE.clear()
    p = tmp_path / "prev.mp3"
    p.write_bytes(b"fake")
    monkeypatch.setattr(e, "fetch_deezer_preview", lambda t, a: str(p))

    def boom(path):
        raise RuntimeError("model blew up")

    monkeypatch.setattr(e, "embed_preview", boom)
    assert e.get_vector("Song", "Artist") is None
