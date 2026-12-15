def test_reward_grades(tmp_path):
    from shuffle.store import init_db, log_play, get_recent
    db = str(tmp_path / "t.db")
    init_db(db)
    log_play(db, "abc", skipped_at_ms=8000, duration_ms=200000, reward=-1.0)
    log_play(db, "def", skipped_at_ms=None, duration_ms=200000, reward=1.0)
    rows = get_recent(db, 2)
    assert rows[0]["track_id"] == "def"
    assert rows[1]["reward"] == -1.0


def test_embedding_cache_roundtrip(tmp_path):
    from shuffle.store import init_db, get_embedding, put_embedding
    db = str(tmp_path / "e.db")
    init_db(db)
    assert get_embedding(db, "Artist - Song") is None
    put_embedding(db, "Artist - Song", [0.1, -0.2, 0.3])
    assert get_embedding(db, "Artist - Song") == [0.1, -0.2, 0.3]
