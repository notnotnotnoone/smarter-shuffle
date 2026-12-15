import time

from shuffle.engine import pool
from shuffle import store
from shuffle.config import DiscoveryConfig


def mapped(sp, title, artist):
    return {"id": f"sp-{title}", "uri": f"spotify:track:sp-{title}", "title": title, "artist": artist}


def found(band, n, prefix=None):
    p = prefix or band
    return [{"title": f"{p}{i}", "artist": f"{p}-artist{i}", "band": band, "via": band} for i in range(n)]


def library(n):
    return [{"id": f"old{i}", "uri": f"spotify:track:old{i}", "title": f"old{i}",
             "artist": f"old-artist{i}"} for i in range(n)]


def filler(tmp_path, **kw):
    db = str(tmp_path / "s.db")
    store.init_db(db)
    known = kw.pop("known", {"ids": set(), "songs": set(), "library": library(20)})
    kw.setdefault("near_fn", lambda t, a: found("near", 15))
    kw.setdefault("mid_fn", lambda a: found("mid", 10))
    kw.setdefault("far_fn", lambda a: found("far", 8))
    kw.setdefault("map_fn", mapped)
    return db, pool.Filler(None, db, DiscoveryConfig(), known,
                           extract_fn=lambda t, a: {"master_vec": [1.0, 0.0]}, **kw)


def fill(f, recent=frozenset()):
    return f.fill_once({"title": "seed", "artist": "me"}, [1.0, 0.0], set(), set(recent))


def test_fill_reaches_band_targets(tmp_path):
    db, f = filler(tmp_path)
    assert fill(f) == {"near": 10, "mid": 6, "far": 4, "old": 8}
    assert fill(f) == {"near": 0, "mid": 0, "far": 0, "old": 0}
    entry = next(e for e in store.pool_list(db) if e["band"] == "near")
    assert (entry["side"], entry["track_id"]) == ("new", "sp-near0")
    assert store.get_track_features(db, "near-artist0 - near0")


def test_known_songs_and_known_matches_never_enter(tmp_path):
    from shuffle.engine import pipeline

    known = {"ids": {"sp-near1"}, "songs": {pipeline.song_key("near0", "near-artist0")}, "library": []}
    db, f = filler(tmp_path, known=known)
    fill(f)
    ids = {e["track_id"] for e in store.pool_list(db)}
    assert "sp-near0" not in ids and "sp-near1" not in ids and "sp-near2" in ids


def test_played_songs_never_enter_as_new(tmp_path):
    db, f = filler(tmp_path, meta_fn=lambda tid: {"title": "near1", "artist": "near-artist1"})
    store.log_play(db, "sp-near0", None, 1000, 1.0)
    store.log_play(db, "other-version", None, 1000, 1.0)
    fill(f)
    ids = {e["track_id"] for e in store.pool_list(db)}
    assert "sp-near0" not in ids and "sp-near1" not in ids


def test_same_song_from_two_bands_is_kept_once(tmp_path):
    dup = {"title": "dup", "artist": "x", "via": "v"}
    db, f = filler(tmp_path, near_fn=lambda t, a: [{**dup, "band": "near"}],
                   mid_fn=lambda a: [{**dup, "band": "mid"}])
    fill(f)
    assert len([e for e in store.pool_list(db) if e["title"] == "dup"]) == 1


def test_one_entry_per_artist_and_recent_artists_skipped(tmp_path):
    same = [{"title": f"s{i}", "artist": "Same", "band": "near", "via": "v"} for i in range(3)]
    same.append({"title": "r", "artist": "Recent", "band": "near", "via": "v"})
    db, f = filler(tmp_path, near_fn=lambda t, a: same)
    fill(f, recent={"recent"})
    assert [e["title"] for e in store.pool_list(db) if e["band"] == "near"] == ["s0"]


def test_prune_drops_stale_near_after_two_plays_and_old_entries_after_a_day(tmp_path):
    db, f = filler(tmp_path)
    fill(f)
    store.log_play(db, "p1", None, 1000, 1.0)
    assert pool.prune(db, time.time()) == 0
    store.log_play(db, "p2", None, 1000, 1.0)
    assert pool.prune(db, time.time()) == 10
    assert pool.prune(db, time.time() + 86401) == 18
    assert store.pool_list(db) == []


def test_failing_source_leaves_band_short_but_fill_continues(tmp_path):
    def boom(a):
        raise TimeoutError()

    db, f = filler(tmp_path, mid_fn=boom)
    counts = fill(f)
    assert counts["mid"] == 0 and counts["near"] == 10 and counts["far"] == 4


def test_refilling_one_old_song_only_samples_a_few(tmp_path):
    seen = {}

    def old_fn(lib, last, session, now, **kw):
        seen.update(kw)
        return []

    db, f = filler(tmp_path, old_fn=old_fn)
    fill(f)
    assert seen["sample"] == 24
    for i in range(7):
        store.pool_add(db, {"track_id": f"o{i}", "side": "old", "band": "old", "title": "t",
                            "artist": f"a{i}", "uri": "u", "via": "v", "born_plays": 0,
                            "created": time.time()})
    fill(f)
    assert seen["sample"] == 3


def test_kick_fills_on_a_background_thread(tmp_path):
    db, f = filler(tmp_path)
    f.start(lambda: {"seed": {"title": "seed", "artist": "me"}, "taste_vec": None,
                     "session_ids": set(), "recent_artists": set()})
    try:
        deadline = time.time() + 10
        while len(store.pool_list(db)) < 28 and time.time() < deadline:
            time.sleep(0.05)
    finally:
        f.stop()
    assert len(store.pool_list(db)) == 28


def test_old_chooser_is_told_what_was_queued_this_session(tmp_path):
    seen = []

    def old_fn(lib, last, session, now, **kw):
        seen.append(session)
        return []

    db, f = filler(tmp_path, old_fn=old_fn,
                   known={"ids": set(), "songs": set(), "library": [], "session": {"q1"}})
    f.fill_once({"title": "seed", "artist": "me"}, None, {"p1"}, set())
    assert seen == [{"p1", "q1"}]
