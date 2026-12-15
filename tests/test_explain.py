def test_desc_under_300():
    from shuffle.engine.explain import make_reason, to_playlist_desc
    r = make_reason({"title": "Midnight Drive"}, {"title": "Nightcall"}, {"title": "Kavinsky"}, False, 0.87)
    d = to_playlist_desc(r)
    assert len(d) <= 300 and "Nightcall" in d
