from shuffle.music.spotify_map import map_to_spotify


def _item(tid="abc", name="Nightcall", artist="Kavinsky"):
    return {"id": tid, "uri": f"spotify:track:{tid}", "name": name,
            "artists": [{"name": artist}]}


class Hit:
    def search(self, **kw):
        return {"tracks": {"items": [_item()]}}


class Miss:
    def search(self, **kw):
        return {"tracks": {"items": []}}


class Boom:
    def search(self, **kw):
        raise RuntimeError("spotify down")


def test_hit():
    m = map_to_spotify(Hit(), "Nightcall", "Kavinsky")
    assert m == {"id": "abc", "uri": "spotify:track:abc",
                 "title": "Nightcall", "artist": "Kavinsky"}


def test_miss_returns_none():
    assert map_to_spotify(Miss(), "Nope", "Nobody") is None


def test_exception_returns_none():
    assert map_to_spotify(Boom(), "Nightcall", "Kavinsky") is None


def test_empty_title_returns_none():
    assert map_to_spotify(Hit(), "", "") is None
