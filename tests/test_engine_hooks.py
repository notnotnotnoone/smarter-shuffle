from shuffle.engine import daemon
from shuffle.engine import pipeline


def playing(tid, pos):
    return {"item": {"id": tid, "duration_ms": 100000}, "progress_ms": pos,
            "context": {"uri": "spotify:playlist:seed"}}


def test_poll_loop_reports_ticks_and_grades(tmp_path, monkeypatch):
    import time
    monkeypatch.setattr(time, "sleep", lambda s: None)
    frames = iter([playing("a", 1000), playing("a", 5000), playing("b", 0)])

    class SP:
        def current_playback(self):
            return next(frames)

    ticks, grades = [], []
    daemon.poll_loop(SP(), "seed", db_path=str(tmp_path / "s.db"), max_iters=3,
                     on_tick=ticks.append, on_grade=lambda *a: grades.append(a))
    assert [t["item"]["id"] for t in ticks] == ["a", "a", "b"]
    assert grades == [("a", -1.0, 5000)]


def test_queue_next_reports_the_decision_and_uses_route_target(tmp_path, monkeypatch):
    from shuffle import store
    db = str(tmp_path / "s.db")
    store.init_db(db)
    monkeypatch.setattr(pipeline.spotify_map, "map_to_spotify",
                        lambda sp, t, a: {"id": "sp1", "uri": "u", "title": t, "artist": a})
    monkeypatch.setattr("random.random", lambda: 0.99)
    vecs = {"left": [1.0, 0.0], "right": [0.0, 1.0]}

    class SP:
        def add_to_queue(self, uri):
            pass

    seen = []
    pipeline.queue_next(
        SP(), db, [], [], lambda tid: {},
        cand_fn=lambda ids: [{"yt_id": "1", "title": "left", "artist": "x"},
                             {"yt_id": "2", "title": "right", "artist": "y"}],
        extract_fn=lambda title, artist: {"master_vec": vecs[title]},
        target_fn=lambda: [0.0, 1.0],
        on_decision=lambda *a: seen.append(a),
    )
    scored, chosen, mapped, reason = seen[0]
    assert chosen["title"] == "right" and mapped["id"] == "sp1"
    assert {"score", "cosine", "yt_rank", "novelty"} <= set(scored[0])
