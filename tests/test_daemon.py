def test_grade_reward():
    from shuffle.engine.daemon import grade_reward
    assert grade_reward(8000, 200000, False) == -1.0
    assert grade_reward(40000, 200000, False) == -0.3
    assert grade_reward(None, 200000, False) == 1.0
    assert grade_reward(None, 200000, True) == 2.5


def _pb(track_id, progress, duration=200000, ctx="spotify:playlist:SEED"):
    return {"item": {"id": track_id, "duration_ms": duration},
            "progress_ms": progress,
            "context": {"uri": ctx}}


def test_poll_logs_skip_and_queues(monkeypatch, tmp_path):
    from shuffle import store
    from shuffle.engine import daemon
    monkeypatch.setattr("time.sleep", lambda s: None)
    db = str(tmp_path / "s.db")
    plays = [_pb("A", 8000), _pb("B", 1000)]
    sp = type("SP", (), {"current_playback": lambda self: plays.pop(0) if plays else None})()
    queued, descs = [], []
    daemon.poll_loop(sp, "SEED", db_path=db,
                     queue_fn=lambda tid, r: queued.append((tid, r)) or {"t": tid},
                     desc_fn=lambda reason: descs.append(reason) or "d",
                     interval=0, max_iters=2)
    rows = store.get_recent(db, 5)
    assert rows[0]["track_id"] == "A" and rows[0]["reward"] == -1.0
    assert queued and queued[0][0] == "A"


def test_poll_replay_beats_finish(monkeypatch, tmp_path):
    from shuffle import store
    from shuffle.engine import daemon
    monkeypatch.setattr("time.sleep", lambda s: None)
    db = str(tmp_path / "r.db")
    plays = [_pb("A", 50000), _pb("A", 10000), _pb("B", 500)]
    sp = type("SP", (), {"current_playback": lambda self: plays.pop(0) if plays else None})()
    daemon.poll_loop(sp, "SEED", db_path=db, interval=0, max_iters=3)
    rows = store.get_recent(db, 5)
    assert rows[0]["reward"] == 2.5


def test_poll_survives_api_blip(monkeypatch, tmp_path):
    from shuffle import store
    from shuffle.engine import daemon
    monkeypatch.setattr("time.sleep", lambda s: None)
    db = str(tmp_path / "b.db")
    calls = {"n": 0}
    def _cur(self):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("boom")
        return _pb("A", 9000)
    sp = type("SP", (), {"current_playback": _cur})()
    daemon.poll_loop(sp, "SEED", db_path=db, interval=0, max_iters=3)
    assert calls["n"] >= 2  # didn't crash, backed off and continued
