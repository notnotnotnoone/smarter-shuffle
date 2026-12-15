import time

from shuffle.engine import daemon
from shuffle.engine import runner as main
from shuffle.engine import pipeline
from shuffle.engine import pool
from shuffle.web import server
from shuffle import store
from shuffle.config import DiscoveryConfig
from shuffle.engine.controls import Controls


def test_vetoed_track_is_skipped_once_when_it_starts(tmp_path, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    frames = iter([{"item": {"id": "a", "duration_ms": 1000}, "progress_ms": 0},
                   {"item": {"id": "v", "duration_ms": 1000}, "progress_ms": 0},
                   {"item": {"id": "v", "duration_ms": 1000}, "progress_ms": 10}])

    class SP:
        skips = 0

        def current_playback(self):
            return next(frames)

        def next_track(self):
            self.skips += 1

    sp, vetoed = SP(), {"v"}

    def should_skip(tid):
        if tid not in vetoed:
            return False
        vetoed.discard(tid)
        return True

    daemon.poll_loop(sp, "seed", db_path=str(tmp_path / "s.db"), max_iters=3,
                     should_skip=should_skip)
    assert sp.skips == 1


def run_engine(tmp_path, monkeypatch, drive, **run_kw):
    """main.run with fake Spotify and filler; drive(loop_kwargs, filler) stands in for the poll loop."""
    db = str(tmp_path / "s.db")
    store.init_db(db)

    class SP:
        def next_track(self):
            pass

        def track(self, tid):
            return {"name": f"title-{tid}", "artists": [{"name": f"artist-{tid}"}]}

    class FakeFiller:
        def __init__(self, *a, **k):
            self.kicks, self.stopped = 0, False

        def start(self, get_context):
            self.get_context = get_context

        def kick(self):
            self.kicks += 1

        def stop(self):
            self.stopped = True

    fillers = []

    def make(*a, **k):
        fillers.append(FakeFiller())
        return fillers[-1]

    monkeypatch.setattr(main, "_load_dotenv", lambda *a: None)
    monkeypatch.setattr(main, "build_spotify", lambda: SP())
    monkeypatch.setattr(main, "known_songs",
                        lambda sp, pid: {"ids": set(), "songs": set(), "seed_ids": [], "library": []})
    monkeypatch.setattr(pool, "Filler", make)
    monkeypatch.setattr(daemon, "poll_loop", lambda sp, seed, **kw: drive(kw, fillers[0]))
    main.run("seed", db, extract_fn=lambda t, a: {"master_vec": [1.0, 0.0]}, **run_kw)
    return fillers[0], db


def playback(tid, context="spotify:playlist:seed"):
    return {"item": {"id": tid, "name": tid, "artists": [{"name": "me"}]}, "is_playing": True,
            "context": {"uri": context}}


def test_queue_fn_uses_pool_then_kicks_filler(tmp_path, monkeypatch):
    calls, queued = [], []

    def from_pool(sp, db, controls, taste, features, weights, **kw):
        calls.append(kw)
        kw["on_decision"]([], {}, {"id": "t9"}, {"track": "x"})
        return {"track": "x"}

    monkeypatch.setattr(pipeline, "queue_from_pool", from_pool)

    def drive(kw, filler):
        assert kw["queue_fn"]("prev", 1.0) == {"track": "x"}

    filler, _ = run_engine(tmp_path, monkeypatch, drive,
                           on_queued=lambda reason, mapped: queued.append(mapped["id"]))
    assert filler.kicks == 1 and filler.stopped and queued == ["t9"]
    assert calls[0]["known"] is not None and callable(calls[0]["fallback"])


def test_filler_only_works_while_the_seed_playlist_plays(tmp_path, monkeypatch):
    seen = {}

    def drive(kw, filler):
        assert filler.get_context() is None
        kw["on_tick"](playback("a", context="spotify:album:z"))
        assert filler.get_context() is None and filler.kicks == 0
        store.log_play(str(tmp_path / "s.db"), "p1", None, 1000, 1.0)
        kw["on_tick"](playback("b"))
        seen.update(filler.get_context())
        kw["on_tick"](playback("b"))

    filler, _ = run_engine(tmp_path, monkeypatch, drive)
    assert filler.kicks == 1
    assert seen["seed"] == {"title": "b", "artist": "me"}
    assert seen["session_ids"] == {"p1", "b"}
    assert seen["recent_artists"] == {"artist-p1", "me"}
    assert seen["taste_vec"]


def test_vetoes_reach_the_poll_loop(tmp_path, monkeypatch):
    controls = Controls(str(tmp_path / "s.db"), DiscoveryConfig())
    controls.veto("v")
    got = []

    def drive(kw, filler):
        got.extend([kw["should_skip"]("v"), kw["should_skip"]("v")])

    run_engine(tmp_path, monkeypatch, drive, controls=controls)
    assert got == [True, False]


def test_engine_state_reports_controls(tmp_path):
    engine = server.Engine(root=str(tmp_path))
    assert engine.state()["controls"] == {"reach": 0.3, "blend": 0.33, "paused": False}


def test_pool_decisions_explain_themselves(tmp_path):
    engine = server.Engine(root=str(tmp_path), extract_fn=lambda t, a: None)
    reason = {"track": "Song", "artist": "Band", "side": "new", "band": "far",
              "via": "tag shoegaze", "dsp_flow": None, "wildcard": True}
    pick = {"yt_id": "t1", "title": "Song", "artist": "Band", "score": 0.5}
    engine.on_decision([pick], pick, {"id": "t1", "title": "Song", "artist": "Band"}, reason)
    assert engine.last_decision["reason_text"] == "Far jump via tag shoegaze — Song by Band."
    assert engine.last_decision["chosen"]["track_id"] == "t1"


def test_transition_is_scored_from_the_song_now_playing(tmp_path, monkeypatch):
    got, sessions = [], []

    def from_pool(sp, db, controls, taste, features, weights, **kw):
        got.append(features)
        sessions.append(set(kw["known"]["session"]))

    monkeypatch.setattr(pipeline, "queue_from_pool", from_pool)

    def drive(kw, filler):
        db = str(tmp_path / "s.db")
        store.put_track_features(db, "me - a", {"dsp": {"bpm": 70}})
        store.put_track_features(db, "me - b", {"dsp": {"bpm": 150}})
        kw["on_tick"](playback("a"))
        filler.get_context()
        kw["on_tick"](playback("b"))  # the filler has not run for b yet
        kw["queue_fn"]("a", 1.0)

    run_engine(tmp_path, monkeypatch, drive)
    assert got[0]["dsp"] == {"bpm": 150}
    assert sessions[0] == {"a", "b"}


def test_a_saved_pause_is_lifted_when_no_remote_can_resume_it(tmp_path, monkeypatch):
    monkeypatch.delenv("DISCORD_BOT_TOKEN", raising=False)
    controls = Controls(str(tmp_path / "s.db"), DiscoveryConfig())
    controls.set_paused(True)
    run_engine(tmp_path, monkeypatch, lambda kw, filler: None, controls=controls)
    assert controls.paused is False


def test_a_saved_pause_is_kept_when_the_remote_is_there(tmp_path, monkeypatch):
    from shuffle.remote import discord_bot as remote_discord

    class Bot:
        def stop(self):
            pass

    monkeypatch.setattr(remote_discord, "start_from_env", lambda *a: Bot())
    controls = Controls(str(tmp_path / "s.db"), DiscoveryConfig())
    controls.set_paused(True)
    run_engine(tmp_path, monkeypatch, lambda kw, filler: None, controls=controls)
    assert controls.paused is True
