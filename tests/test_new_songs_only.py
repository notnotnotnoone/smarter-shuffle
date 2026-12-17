import pytest

from shuffle.engine import runner as main
from shuffle.engine import pipeline
from shuffle import store


class SP:
    """Spotify stand-in: search returns the song it was asked for unless remapped."""

    def __init__(self, remap=None):
        self.remap = remap or {}
        self.queued = []

    def search(self, q, type="track", limit=1):
        tid, name, artist = self.remap.get(q, (f"new-{q}", q.split(" ", 1)[1], q.split(" ", 1)[0]))
        return {"tracks": {"items": [{"id": tid, "uri": tid, "name": name,
                                      "artists": [{"name": artist}]}]}}

    def add_to_queue(self, uri):
        self.queued.append(uri)


def queue(tmp_path, sp, titles, known):
    db = str(tmp_path / "s.db")
    store.init_db(db)
    cands = [{"yt_id": t, "title": t, "artist": "art"} for t in titles]
    pipeline.queue_next(sp, db, [], [], lambda tid: {}, cand_fn=lambda ids: cands,
                        extract_fn=lambda t, a: {"master_vec": [1.0, 0.0]}, known=known)
    return sp.queued


def known(*titles, ids=()):
    return {"ids": set(ids), "songs": {pipeline.song_key(t, "art") for t in titles}}


def test_known_songs_are_skipped_even_with_video_suffixes(tmp_path):
    got = queue(tmp_path, SP(), ["Liked (Official Video)", "Old - Remastered 2011", "fresh"],
                known("liked", "old"))
    assert got == ["new-art fresh"]


def test_nothing_is_queued_when_every_candidate_is_known(tmp_path):
    assert queue(tmp_path, SP(), ["a", "b"], known("a", "b")) == []


def test_spotify_match_that_is_already_saved_is_passed_over(tmp_path, monkeypatch):
    monkeypatch.setattr("random.random", lambda: 0.99)
    sp = SP(remap={"art sneaky": ("saved-id", "Other Name", "art")})
    assert queue(tmp_path, sp, ["sneaky", "fresh"], known(ids=["saved-id"])) == ["new-art fresh"]


def test_old_play_history_counts_as_known(tmp_path):
    db = str(tmp_path / "s.db")
    store.init_db(db)
    store.log_play(db, "heard-id", None, 100, 1.0)
    sp = SP(remap={"art heard": ("heard-id", "heard", "art")})
    assert queue(tmp_path, sp, ["heard"], known()) == []


def test_known_songs_reads_every_page_of_playlist_and_liked():
    def page(prefix, offset, total=120):
        items = [{"track": {"id": f"{prefix}{i}", "name": f"{prefix}{i}", "artists": [{"name": "x"}]}}
                 for i in range(offset, min(offset + 50, total))]
        return {"items": items, "next": offset + 50 < total or None}

    class Lib:
        def playlist_items(self, pid, limit=50, offset=0):
            return page("p", offset)

        def current_user_saved_tracks(self, limit=50, offset=0):
            return page("l", offset)

    got = main.known_songs(Lib(), "seed")
    assert len(got["ids"]) == 240 and pipeline.song_key("l119", "x") in got["songs"]
    assert got["seed_ids"][:2] == ["p0", "p1"] and len(got["seed_ids"]) == 120


def test_known_songs_reads_playlist_entries_under_item():
    # Spotify's /playlists/{id}/items nests the song under "item"; Liked Songs still uses "track".
    class Lib:
        def playlist_items(self, pid, limit=50, offset=0):
            return {"items": [{"item": {"id": "p0", "name": "n", "artists": [{"name": "x"}]}}]}

        def current_user_saved_tracks(self, limit=50, offset=0):
            return {"items": []}

    assert main.known_songs(Lib(), "seed")["seed_ids"] == ["p0"]


def test_known_songs_explains_premium_block():
    class Blocked:
        def playlist_items(self, pid, limit=50, offset=0):
            raise RuntimeError("http status: 403 - Active premium subscription required for the owner of the app.")

    with pytest.raises(RuntimeError) as err:
        main.known_songs(Blocked(), "seed")
    assert "Premium" in str(err.value) and "User Management" in str(err.value)
