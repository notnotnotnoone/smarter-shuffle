import random

from shuffle import store
from shuffle.engine.old_songs import choose_old

NOW = 1_800_000_000.0
DAY = 86400


def lib(ids):
    return [{"id": i, "uri": f"spotify:track:{i}", "title": i, "artist": f"art-{i}"} for i in ids]


def test_recent_and_session_songs_are_excluded():
    got = choose_old(lib(["a", "b", "c"]), {"a": NOW - DAY, "c": NOW - 10 * DAY}, {"b"}, NOW)
    assert [s["id"] for s in got] == ["c"]


def test_all_recent_gives_no_old():
    assert choose_old(lib(["a"]), {"a": NOW - 3600}, set(), NOW) == []
    assert choose_old([], {}, set(), NOW) == []


def test_best_fit_wins_when_vectors_given():
    vecs = {"close": [1.0, 0.0], "far": [0.0, 1.0]}
    got = choose_old(lib(["far", "close", "unknown"]), {}, set(), NOW, n=1,
                     vec_fn=lambda t, a: vecs.get(t), taste_vec=[1.0, 0.0], rng=random.Random(1))
    assert got[0]["id"] == "close"


def test_vec_lookups_are_capped_by_sample():
    seen = []
    choose_old(lib([str(i) for i in range(100)]), {}, set(), NOW, n=2, sample=5,
               vec_fn=lambda t, a: seen.append(t), taste_vec=[1.0])
    assert len(seen) == 5


def test_via_says_when_last_heard():
    got = choose_old(lib(["a"]), {"a": NOW - 5 * DAY}, set(), NOW)
    assert got[0]["via"] == "last heard 5 days ago" and got[0]["band"] == "old"
    assert choose_old(lib(["b"]), {}, set(), NOW)[0]["via"] == "never played here"


def test_last_played_is_newest_play_in_epoch_seconds(tmp_path):
    import time

    db = str(tmp_path / "s.db")
    store.init_db(db)
    store.log_play(db, "a", None, 1000, 1.0)
    assert abs(store.last_played(db)["a"] - time.time()) < 60
