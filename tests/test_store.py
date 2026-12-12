def test_reward_grades(tmp_path):
    from store import init_db, log_play, get_recent
    db = str(tmp_path / "t.db")
    init_db(db)
    log_play(db, "abc", skipped_at_ms=8000, duration_ms=200000, reward=-1.0)
    log_play(db, "def", skipped_at_ms=None, duration_ms=200000, reward=1.0)
    rows = get_recent(db, 2)
    assert rows[0]["track_id"] == "def"
    assert rows[1]["reward"] == -1.0
