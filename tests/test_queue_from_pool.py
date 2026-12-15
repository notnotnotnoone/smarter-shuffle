import time

from shuffle.engine import explain
from shuffle.engine import pipeline
from shuffle import store
from shuffle.config import DiscoveryConfig, RerankWeights
from shuffle.engine.controls import Controls

W = RerankWeights().as_dict()


class SP:
    def __init__(self):
        self.queued = []

    def add_to_queue(self, uri):
        self.queued.append(uri)


def setup(tmp_path, *entries, reach=None, blend=None):
    db = str(tmp_path / "s.db")
    store.init_db(db)
    for tid, band, feat in entries:
        store.pool_add(db, {"track_id": tid, "side": "old" if band == "old" else "new", "band": band,
                            "title": tid, "artist": "art", "uri": f"uri-{tid}", "via": f"via-{band}",
                            "born_plays": 0, "created": time.time()})
        if feat:
            store.put_track_features(db, f"art - {tid}", feat)
    controls = Controls(db, DiscoveryConfig())
    if reach is not None:
        controls.nudge("reach", reach - controls.reach)
    if blend is not None:
        controls.nudge("blend", blend - controls.blend)
    return db, controls


def queue(db, controls, sp, rng=lambda: 0.99, cur=None, **kw):
    return pipeline.queue_from_pool(sp, db, controls, [1.0, 0.0], cur, W, rng=rng, **kw)


def pooled(db):
    return {e["track_id"] for e in store.pool_list(db)}


def test_pick_comes_from_rolled_band_and_leaves_pool(tmp_path):
    db, c = setup(tmp_path, ("near1", "near", None), ("far1", "far", None), reach=1.0)
    sp, known = SP(), {"ids": set(), "songs": set()}
    reason = queue(db, c, sp, known=known)
    assert reason["band"] == "far" and reason["wildcard"] is True and sp.queued == ["uri-far1"]
    assert pooled(db) == {"near1"}
    assert "far1" in known["ids"] and ("far1", "art") in known["songs"]


def test_old_side_is_rolled_by_blend(tmp_path):
    db, c = setup(tmp_path, ("near1", "near", None), ("old1", "old", None), blend=1.0)
    assert queue(db, c, SP())["side"] == "old"


def test_blend_one_with_no_old_picks_new(tmp_path):
    db, c = setup(tmp_path, ("near1", "near", None), blend=1.0)
    assert queue(db, c, SP(), rng=lambda: 0.0)["side"] == "new"


def test_stale_entries_are_dropped_instead_of_queued(tmp_path):
    db, c = setup(tmp_path, ("near1", "near", None), ("old1", "old", None), blend=1.0)
    store.log_play(db, "old1", None, 1000, 1.0)
    store.log_play(db, "near1", None, 1000, 1.0)
    sp = SP()
    assert queue(db, c, sp, fallback=lambda: {"track": "live"}) == {"track": "live"}
    assert sp.queued == [] and pooled(db) == set()


def test_empty_pool_falls_back_to_live_path(tmp_path):
    db, c = setup(tmp_path)
    assert queue(db, c, SP(), fallback=lambda: {"track": "live"}) == {"track": "live"}


def test_paused_queues_nothing(tmp_path):
    db, c = setup(tmp_path, ("near1", "near", None))
    c.set_paused(True)
    sp = SP()
    assert queue(db, c, sp, fallback=lambda: {"track": "live"}) is None and sp.queued == []


def test_failed_queue_keeps_the_entry(tmp_path):
    class Broken:
        def add_to_queue(self, uri):
            raise RuntimeError("no device")

    db, c = setup(tmp_path, ("near1", "near", None))
    assert queue(db, c, Broken()) is None and pooled(db) == {"near1"}


def test_far_ranking_prefers_smooth_transition(tmp_path):
    cur = {"dsp": {"bpm": 120.0, "musical_key": "C major"}}
    db, c = setup(
        tmp_path,
        ("tasty", "far", {"master_vec": [1.0, 0.0], "dsp": {"bpm": 75.0, "musical_key": "F# minor"}}),
        ("smooth", "far", {"master_vec": [0.0, 1.0], "dsp": {"bpm": 120.0, "musical_key": "C major"}}),
        reach=1.0)
    decisions = []
    reason = queue(db, c, SP(), cur=cur, on_decision=lambda *a: decisions.append(a))
    assert reason["track"] == "smooth" and reason["dsp_flow"] == 1.0
    scored, pick, mapped, _ = decisions[0]
    assert pick["yt_id"] == "smooth" and mapped["id"] == "smooth" and len(scored) == 2
    assert {"score", "cosine", "yt_rank", "novelty"} <= set(scored[0])


def test_playlist_desc_copy_for_each_side():
    entry = {"title": "Song", "artist": "Band", "side": "new", "band": "far", "via": "tag shoegaze"}
    far = explain.to_playlist_desc(explain.make_pool_reason(entry, 0.8, 0.93))
    assert far == "Far jump via tag shoegaze — Song by Band, BPM match 0.9."
    mid = explain.make_pool_reason({**entry, "band": "mid", "via": "similar to X"}, 0.8, None)
    assert explain.to_playlist_desc(mid) == "New: Song by Band (similar to X)."
    old = explain.make_pool_reason(
        {**entry, "side": "old", "band": "old", "via": "last heard 5 days ago"}, 0.8, None)
    assert explain.to_playlist_desc(old) == "Old favorite: Song by Band — last heard 5 days ago."
    assert len(explain.to_playlist_desc({**old, "track": "x" * 400})) == 300


def test_old_song_queued_this_session_is_not_queued_again(tmp_path):
    db, c = setup(tmp_path, ("old1", "old", None), blend=1.0)
    sp, known = SP(), {"ids": set(), "songs": set()}
    queue(db, c, sp, known=known)
    # The filler can re-add it before it has played (no play logged yet).
    store.pool_add(db, {"track_id": "old1", "side": "old", "band": "old", "title": "old1",
                        "artist": "art", "uri": "uri-old1", "via": "v", "born_plays": 0,
                        "created": time.time()})
    assert queue(db, c, sp, known=known, fallback=lambda: None) is None
    assert sp.queued == ["uri-old1"] and pooled(db) == set()
