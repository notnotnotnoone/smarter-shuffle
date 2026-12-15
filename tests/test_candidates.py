def test_dedupes():
    from shuffle.music.candidates import dedupe
    inp = [{"yt_id": "a"}, {"yt_id": "a"}, {"yt_id": "b"}]
    assert [x["yt_id"] for x in dedupe(inp)] == ["a", "b"]


def test_dedupe_preserves_first_occurrence():
    from shuffle.music.candidates import dedupe
    inp = [
        {"yt_id": "a", "title": "first"},
        {"yt_id": "a", "title": "second"},
        {"yt_id": "b", "title": "third"},
    ]
    out = dedupe(inp)
    assert out == [
        {"yt_id": "a", "title": "first"},
        {"yt_id": "b", "title": "third"},
    ]


def test_get_candidates_uses_watch_playlist_and_dedupes(monkeypatch):
    from shuffle.music import candidates as c

    calls = []

    class FakeYT:
        def get_watch_playlist(self, videoId=None, limit=20):
            calls.append((videoId, limit))
            return {
                "tracks": [
                    {"videoId": "x", "title": "X", "artists": [{"name": "AX"}]},
                    {"videoId": "y", "title": "Y", "artists": [{"name": "AY"}]},
                ]
            }

    monkeypatch.setattr(c, "YTMusic", FakeYT)
    out = c.get_candidates(["s1", "s2"], limit=50)
    # 2 seeds x same 2 tracks -> deduped to 2
    assert [t["yt_id"] for t in out] == ["x", "y"]
    assert out[0] == {"yt_id": "x", "title": "X", "artist": "AX"}
    assert [vid for vid, _ in calls] == ["s1", "s2"]


def test_get_candidates_limits_seeds_and_total(monkeypatch):
    from shuffle.music import candidates as c

    seen = []

    class FakeYT:
        def get_watch_playlist(self, videoId=None, limit=20):
            seen.append(videoId)
            return {
                "tracks": [
                    {"videoId": f"{videoId}-{i}", "title": f"T{i}",
                     "artists": [{"name": "A"}]}
                    for i in range(20)
                ]
            }

    monkeypatch.setattr(c, "YTMusic", FakeYT)
    out = c.get_candidates(["s1", "s2", "s3", "s4", "s5"], limit=50)
    # only first 3 seeds used, 3*20=60 raw -> trimmed to 50
    assert seen == ["s1", "s2", "s3"]
    assert len(out) == 50


def test_get_candidates_survives_seed_errors(monkeypatch):
    from shuffle.music import candidates as c

    class FakeYT:
        def get_watch_playlist(self, videoId=None, limit=20):
            if videoId == "bad":
                raise RuntimeError("boom")
            return {
                "tracks": [
                    {"videoId": "ok1", "title": "T", "artists": [{"name": "A"}]}
                ]
            }

    monkeypatch.setattr(c, "YTMusic", FakeYT)
    out = c.get_candidates(["bad", "good"], limit=50)
    assert [t["yt_id"] for t in out] == ["ok1"]
