from shuffle.music import sources


def lastfm(similar, tops=None, tags=None, tag_tracks=None):
    def get(url, params):
        method, artist = params["method"], params.get("artist")
        if method == "artist.getsimilar":
            return {"similarartists": {"artist": [{"name": n} for n in similar.get(artist, [])]}}
        if method == "artist.gettoptracks":
            names = (tops or {}).get(artist, [f"{artist} song"])
            return {"toptracks": {"track": [{"name": n, "artist": {"name": artist}} for n in names]}}
        if method == "artist.gettoptags":
            return {"toptags": {"tag": [{"name": n} for n in (tags or {}).get(artist, [])]}}
        if method == "tag.gettoptracks":
            return {"tracks": {"track": [{"name": n, "artist": {"name": "someone"}}
                                         for n in (tag_tracks or {}).get(params["tag"], [])]}}
        return {}
    return get


def fake_deezer(url, params):
    path = url.split("api.deezer.com")[1]
    if path == "/search/artist":
        return {"data": [{"id": 1, "name": "A"}]}
    if path == "/artist/1/related":
        return {"data": [{"id": 2, "name": "B"}]}
    if path in ("/artist/1/top", "/artist/2/top"):
        n = path.split("/")[2]
        return {"data": [{"title": f"top{n}", "artist": {"name": "A" if n == "1" else "B"},
                          "album": {"id": int(n) * 10}}]}
    if path == "/album/10":
        return {"genre_id": 132, "genres": {"data": [{"name": "Pop"}]}}
    if path == "/album/20":
        return {"genre_id": 129, "genres": {"data": [{"name": "Jazz"}]}}
    if path == "/chart/129/tracks":
        return {"data": [{"title": "blue", "artist": {"name": "C"}}]}
    return {}


class YT:
    def search(self, q, filter=None, limit=1):
        return [{"videoId": "v1"}]

    def get_watch_playlist(self, videoId, limit=20):
        return {"tracks": [{"videoId": "v1", "title": "seed", "artists": [{"name": "a"}]},
                           {"videoId": "v2", "title": "next one", "artists": [{"name": "b"}]}]}


class Boom:
    def search(self, *a, **k):
        raise TimeoutError()


def test_near_uses_youtube_up_next_and_drops_the_seed():
    got = sources.near("seed", "a", yt=YT())
    assert got == [{"title": "next one", "artist": "b", "band": "near", "via": "after seed"}]


def test_mid_uses_lastfm_similar_artists():
    got = sources.mid("A", http_get=lastfm({"A": ["B", "C"]}), api_key="k")
    assert {(f["artist"], f["band"]) for f in got} == {("B", "mid"), ("C", "mid")}
    assert got[0]["via"] == "similar to A"


def test_mid_reaches_two_hops():
    got = sources.mid("A", http_get=lastfm({"A": ["B"], "B": ["D", "A"]}), api_key="k")
    assert {f["artist"] for f in got} == {"B", "D"}


def test_far_picks_adjacent_tags_not_own_tags():
    get = lastfm({"A": ["B", "C"]},
                 tags={"A": ["rock", "indie"], "B": ["indie", "shoegaze", "seen live", "90s"],
                       "C": ["shoegaze", "seen live", "90s"]},
                 tag_tracks={"shoegaze": ["haze"]})
    got = sources.far("A", http_get=get, api_key="k")
    assert {f["via"] for f in got} == {"tag shoegaze"}
    assert got[0] == {"title": "haze", "artist": "someone", "band": "far", "via": "tag shoegaze"}


def test_mid_far_fall_back_to_deezer_without_key(monkeypatch):
    monkeypatch.delenv("LASTFM_API_KEY", raising=False)
    assert sources.mid("A", http_get=fake_deezer)[0]["artist"] == "B"
    far = sources.far("A", http_get=fake_deezer)
    assert far == [{"title": "blue", "artist": "C", "band": "far", "via": "genre Jazz"}]


def test_every_source_swallows_errors():
    def boom(url, params):
        raise TimeoutError()

    assert sources.near("t", "a", yt=Boom()) == []
    assert sources.mid("a", http_get=boom, api_key="k") == []
    assert sources.far("a", http_get=boom, api_key="k") == []
    assert sources.mid("a", http_get=boom, api_key="") == []
    assert sources.far("a", http_get=boom, api_key="") == []


def test_a_lastfm_key_that_returns_nothing_falls_back_to_deezer():
    def get(url, params):
        if "audioscrobbler" in url:
            return {"error": 10, "message": "Invalid API key"}
        return fake_deezer(url, params)

    assert sources.mid("A", http_get=get, api_key="typo")[0]["artist"] == "B"
    assert sources.far("A", http_get=get, api_key="typo")[0]["via"] == "genre Jazz"
