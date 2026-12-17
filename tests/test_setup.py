import json
from urllib.parse import parse_qs, urlparse
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from shuffle.envfile import read_env, save_env
from shuffle.setup import spotify, state
from shuffle.web import server

PID = "37i9dQZF1DXcBWIGoYBM5M"


def _resp(status, body=None):
    r = MagicMock(status_code=status, ok=status < 400)
    r.json.return_value = body or {}
    return r


def test_playlist_id_accepts_link_uri_and_bare_id():
    for text in (f"https://open.spotify.com/playlist/{PID}?si=abc",
                 f"spotify:playlist:{PID}", f" {PID} "):
        assert spotify.playlist_id(text) == PID
    assert spotify.playlist_id("https://open.spotify.com/track/" + PID) is None


def test_save_env_keeps_other_lines_and_refuses_injected_ones(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# mine\nA=1\nB=2\n", encoding="utf-8")
    save_env({"B": "3\nEVIL=1", "C": "4"}, str(env))
    assert env.read_text(encoding="utf-8") == "# mine\nA=1\nB=3EVIL=1\nC=4\n"


def test_bad_keys_fail_with_help():
    with patch.object(spotify.requests, "post", return_value=_resp(400)):
        ok, msg = spotify.check_keys("i", "s")
    assert not ok and "secret" in msg


def test_network_trouble_never_blocks_setup():
    with patch.object(spotify.requests, "post", side_effect=spotify.requests.ConnectionError()):
        assert spotify.check_keys("i", "s")[0] is True


def test_set_runtime_keeps_comments(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("# note\nruntime: local  # where\n", encoding="utf-8")
    state.set_runtime("modal", str(cfg))
    assert cfg.read_text(encoding="utf-8") == "# note\nruntime: modal  # where\n"


@pytest.fixture
def app(tmp_path, monkeypatch):
    for key in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REDIRECT_URI",
                "SPOTIFY_REFRESH_TOKEN", "SEED_PLAYLIST_ID"):
        monkeypatch.setenv(key, "")  # the API exports what it saves; undo after the test
    (tmp_path / "config.yaml").write_text("runtime: local\n", encoding="utf-8")
    engine = server.Engine(root=str(tmp_path), sp_factory=lambda: None)
    client = TestClient(server.create_app(engine, dist_dir=str(tmp_path / "nodist")),
                        base_url="http://127.0.0.1")
    return client, engine, tmp_path


def test_setup_page_is_served_and_is_where_an_unbuilt_ui_goes(app):
    client, _, _ = app
    assert "Connect your Spotify" in client.get("/setup").text
    assert client.get("/setup/setup.js").status_code == 200
    assert client.get("/", follow_redirects=False).headers["location"] == "/setup"


def test_premium_required_keys_are_rejected_with_help():
    blocked = _resp(403, {"error": {"message": "Active premium subscription required for the owner of the app."}})
    with patch.object(spotify.requests, "post", return_value=_resp(200, {"access_token": "t"})), \
         patch.object(spotify.requests, "get", return_value=blocked):
        ok, msg = spotify.check_keys("i", "s")
    assert not ok and "Premium" in msg and "User Management" in msg


def test_keys_check_still_passes_when_probe_cannot_reach_spotify():
    with patch.object(spotify.requests, "post", return_value=_resp(200, {"access_token": "t"})), \
         patch.object(spotify.requests, "get", side_effect=spotify.requests.ConnectionError()):
        assert spotify.check_keys("i", "s")[0] is True


def test_describe_error_explains_premium_and_allowlist_blocks():
    premium = RuntimeError("http status: 403 - Active premium subscription required for the owner of the app.")
    assert "Premium" in spotify.describe_error(premium)
    allow = RuntimeError("http status: 403 - Check settings on https://developer.spotify.com/dashboard, the user may not be registered.")
    assert "User Management" in spotify.describe_error(allow)
    assert spotify.describe_error(RuntimeError("boom")) == "boom"


def test_saving_keys_never_echoes_the_secret(app):
    client, engine, tmp = app
    with patch.object(spotify.requests, "post", return_value=_resp(200, {"access_token": "t"})), \
         patch.object(spotify.requests, "get", return_value=_resp(200, {})):
        assert client.post("/api/setup/keys", json={"client_id": "abc", "client_secret": "hush"}).json()["ok"]
    assert read_env(str(tmp / ".env"))["SPOTIFY_CLIENT_SECRET"] == "hush"
    assert engine.config["client_id"] == "abc"
    status = client.get("/api/setup/status")
    assert "hush" not in status.text
    assert status.json()["done"] == {"keys": True, "signin": False, "playlist": False}


def test_sign_in_rejects_a_callback_it_did_not_start(app):
    client, _, tmp = app
    save_env({"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b"}, str(tmp / ".env"))
    url = client.post("/api/setup/signin", json={}).json()["url"]
    assert "accounts.spotify.com" in url and "state=" in url
    client.get("/callback?code=x&state=forged", follow_redirects=False)
    assert "expired" in client.get("/api/setup/status").json()["signin_error"]
    assert "SPOTIFY_REFRESH_TOKEN" not in read_env(str(tmp / ".env"))


def test_playlist_needs_a_real_link_and_finish_needs_every_step(app):
    client, _, tmp = app
    assert not client.post("/api/setup/playlist", json={"value": "my songs"}).json()["ok"]
    assert client.post("/api/setup/playlist", json={"value": f"spotify:playlist:{PID}"}).json()["ok"]
    assert read_env(str(tmp / ".env"))["SEED_PLAYLIST_ID"] == PID
    assert not client.post("/api/setup/finish", json={}).json()["ok"]


def test_other_websites_cannot_drive_setup(app):
    client, _, _ = app
    res = client.post("/api/setup/runtime", json={"mode": "modal"}, headers={"origin": "https://evil.example"})
    assert res.status_code == 403


def test_old_json_settings_move_into_env_once(tmp_path):
    old = tmp_path / "spotify-algo-config.json"
    old.write_text(json.dumps({"client_id": "old-id", "discord_token": "x"}), encoding="utf-8")
    engine = server.Engine(root=str(tmp_path))
    assert engine.config["client_id"] == "old-id"
    assert read_env(str(tmp_path / ".env")) == {"SPOTIFY_CLIENT_ID": "old-id"}
    assert not old.exists()


# ---- PKCE (new apps need only a Client ID) ------------------------------------------------


from spotipy.cache_handler import CacheHandler
from spotipy.oauth2 import SpotifyPKCE


class _Cache(CacheHandler):
    def __init__(self):
        self.token = None

    def get_cached_token(self):
        return self.token

    def save_token_to_cache(self, token):
        self.token = token


class FakePKCEAuth(SpotifyPKCE):
    """A real SpotifyPKCE (so the PKCE branch is taken) with the network calls stubbed out."""

    def __init__(self, state="st123"):
        super().__init__(client_id="abcdef0123456789abcdef0123456789",
                         redirect_uri="http://127.0.0.1:27182/callback", state=state,
                         scope="user-read-playback-state", cache_handler=_Cache(), open_browser=False)
        self.url = f"https://accounts.spotify.com/authorize?code_challenge=abc&state={state}"
        self.exchanged = None

    def get_authorize_url(self):
        return self.url

    def get_access_token(self, code=None, check_cache=True):
        assert check_cache is False  # must not silently reuse an old cached token
        self.exchanged = code
        self.cache_handler.save_token_to_cache(
            {"refresh_token": "rt-new", "access_token": "at", "expires_in": 3600, "expires_at": 9e9})

    def refresh_access_token(self, refresh_token):
        return {"access_token": "at2", "refresh_token": refresh_token, "expires_in": 3600, "expires_at": 9e9}


class FakeOAuthSecret:
    """Stands in for spotipy's SpotifyOAuth (old secret-based apps)."""

    def __init__(self, state="old"):
        self.url = f"https://accounts.spotify.com/authorize?state={state}"
        self.cache_handler = _Cache()
        self.exchanged = None

    def get_authorize_url(self):
        return self.url

    def get_access_token(self, code=None, as_dict=True, check_cache=True):
        self.exchanged = code
        self.cache_handler.save_token_to_cache({"refresh_token": "rt-old"})


def test_new_apps_only_need_a_client_id_and_save_pkce_without_a_secret(app):
    client, _, tmp = app
    cid = "abcdef0123456789abcdef0123456789"
    assert not client.post("/api/setup/keys", json={"client_id": "not-a-client-id"}).json()["ok"]
    assert not client.post("/api/setup/keys", json={"client_id": "https://open.spotify.com/app"}).json()["ok"]
    res = client.post("/api/setup/keys", json={"client_id": cid}).json()
    assert res["ok"] and res["pkce"] is True
    env = read_env(str(tmp / ".env"))
    assert env["SPOTIFY_CLIENT_ID"] == cid
    assert not env.get("SPOTIFY_CLIENT_SECRET")
    status = client.get("/api/setup/status").json()
    assert status["done"]["keys"] is True and status["has_secret"] is False


def test_pkce_signin_reuses_the_same_auth_object_and_terminal_callback_returns_html(app):
    client, _, tmp = app
    cid = "abcdef0123456789abcdef0123456789"
    client.post("/api/setup/keys", json={"client_id": cid})
    made = {}

    def make_fake(env, uri, state=None, **kwargs):
        made["auth"] = FakePKCEAuth(state=state)
        return made["auth"]

    with patch.object(spotify, "oauth", side_effect=make_fake) as make:
        res = client.post("/api/setup/signin", json={"client": "tui"}).json()
        fake = made["auth"]
        assert res["ok"] and res["url"] == fake.url
        state_value = parse_qs(urlparse(res["url"]).query)["state"][0]
        page = client.get(f"/callback?code=good-code&state={state_value}", follow_redirects=False)
        assert page.status_code == 200
        assert "return to the terminal" in page.text and "INVALID" not in page.text
        assert make.call_count == 1  # the code_verifier survived from sign-in to callback
    assert fake.exchanged == "good-code"
    env = read_env(str(tmp / ".env"))
    assert env["SPOTIFY_REFRESH_TOKEN"] == "rt-new"
    status = client.get("/api/setup/status").json()
    assert status["done"]["signin"] is True and status["signin_error"] == ""


def test_browser_callback_still_redirects_to_the_setup_page(app):
    client, _, _ = app
    client.post("/api/setup/keys", json={"client_id": "abcdef0123456789abcdef0123456789"})
    made = {}
    with patch.object(spotify, "oauth", side_effect=lambda env, uri, state=None, **k: made.setdefault("auth", FakePKCEAuth(state=state))):
        res = client.post("/api/setup/signin", json={}).json()
        state_value = parse_qs(urlparse(res["url"]).query)["state"][0]
        res = client.get(f"/callback?code=c&state={state_value}", follow_redirects=False)
    assert res.status_code in (302, 307) and res.headers["location"] == "/setup"


def test_legacy_secret_apps_keep_the_old_flow(app):
    client, _, tmp = app
    with patch.object(spotify.requests, "post", return_value=_resp(200, {"access_token": "t"})):
        assert client.post("/api/setup/keys", json={"client_id": "legacy-id", "client_secret": "shh"}).json()["ok"]
    env = read_env(str(tmp / ".env"))
    assert env["SPOTIFY_CLIENT_SECRET"] == "shh"
    assert spotify.uses_pkce(env) is False
    made = {}

    def make_fake_oauth(env, uri, state=None, **kwargs):
        made["auth"] = FakeOAuthSecret(state=state)
        return made["auth"]

    with patch.object(spotify, "oauth", side_effect=make_fake_oauth):
        res = client.post("/api/setup/signin", json={}).json()
        state_value = parse_qs(urlparse(res["url"]).query)["state"][0]
        res = client.get(f"/callback?code=old-code&state={state_value}", follow_redirects=False)
    fake = made["auth"]
    assert res.headers["location"] == "/setup"
    assert fake.exchanged == "old-code"
    assert read_env(str(tmp / ".env"))["SPOTIFY_REFRESH_TOKEN"] == "rt-old"
    status = client.get("/api/setup/status").json()
    assert status["has_secret"] is True and status["done"]["signin"] is True


def test_pkce_authorize_url_has_no_secret_and_keeps_verifier(tmp_path):
    from shuffle.setup import state as setup_state

    env = {"SPOTIFY_CLIENT_ID": "abcdef0123456789abcdef0123456789"}
    auth = spotify.oauth(env, setup_state.REDIRECT, "st", cache_path=str(tmp_path / ".cache"))
    assert type(auth).__name__ == "SpotifyPKCE"
    url = auth.get_authorize_url()
    query = parse_qs(urlparse(url).query)
    assert query["code_challenge_method"] == ["S256"] and "code_challenge" in query
    verifier = auth.code_verifier
    assert verifier and auth.code_verifier == verifier  # same object keeps it for the exchange
    legacy = spotify.oauth({**env, "SPOTIFY_CLIENT_SECRET": "s"}, setup_state.REDIRECT,
                           cache_path=str(tmp_path / ".cache2"))
    assert type(legacy).__name__ == "SpotifyOAuth"


def test_changing_client_id_clears_old_signin_and_token_cache(app):
    client, _, tmp = app
    save_env({"SPOTIFY_CLIENT_ID": "a" * 32, "SPOTIFY_REFRESH_TOKEN": "old"}, str(tmp / ".env"))
    (tmp / ".cache").write_text("{}", encoding="utf-8")
    res = client.post("/api/setup/keys", json={"client_id": "b" * 32}).json()
    assert res["ok"]
    env = read_env(str(tmp / ".env"))
    assert env["SPOTIFY_CLIENT_ID"] == "b" * 32
    assert not env.get("SPOTIFY_REFRESH_TOKEN")
    assert not (tmp / ".cache").exists()


# ---- playlist validation and Liked Songs seed ---------------------------------------------


class FakePlaylistSp:
    def __init__(self, playlist=None, liked=None, owned=None, total=None):
        self._playlist = playlist
        self.liked = liked or []
        self.owned = owned or []
        self.total = total
        self.created = None
        self.added = None
        self.replaced = None

    def playlist(self, pid):
        if self._playlist is False:
            raise Exception("not found")
        info = self._playlist if isinstance(self._playlist, dict) else {"name": "Smarter Shuffle Seed", "images": []}
        tracks = {"total": self.total if self.total is not None else (len(self.liked) or 100)}
        return {"id": pid, **info, "tracks": tracks}

    def current_user_playlists(self, limit=50, offset=0):
        chunk = self.owned[offset:offset + limit]
        return {"items": chunk, "next": "more" if offset + limit < len(self.owned) else None}

    def current_user_saved_tracks(self, limit=50, offset=0):
        chunk = self.liked[offset:offset + limit]
        return {"items": [{"track": t} for t in chunk],
                "next": "more" if offset + limit < len(self.liked) else None}

    def me(self):
        return {"id": "user-1"}

    def user_playlist_create(self, user, name, public=False, description=""):
        self.created = (user, name, public)
        return {"id": "new-seed"}

    def playlist_add_items(self, pid, uris):
        self.added = (pid, list(uris))
        self.total = len(uris)

    def playlist_replace_items(self, pid, uris):
        self.replaced = (pid, list(uris))
        self.total = len(uris)


def _liked(n):
    return [{"id": f"id{i}", "uri": f"spotify:track:id{i}"} for i in range(n)]


def test_liked_seed_creates_a_private_playlist_and_reuses_it_next_time():
    sp = FakePlaylistSp(liked=_liked(120))
    seed = spotify.liked_seed(sp)
    assert seed["id"] == "new-seed" and seed["count"] == 100
    assert sp.created == ("user-1", "Smarter Shuffle Seed", False)
    assert sp.added == ("new-seed", [f"spotify:track:id{i}" for i in range(100)])

    owned = [{"id": "old-seed", "name": "Smarter Shuffle Seed", "owner": {"id": "user-1"}}]
    sp2 = FakePlaylistSp(liked=_liked(6), owned=owned, total=6)
    seed2 = spotify.liked_seed(sp2)
    assert seed2["id"] == "old-seed" and seed2["count"] == 6
    assert sp2.created is None
    assert sp2.replaced == ("old-seed", [f"spotify:track:id{i}" for i in range(6)])


def test_liked_seed_explains_when_there_are_too_few_liked_songs():
    with pytest.raises(spotify.SeedError) as err:
        spotify.liked_seed(FakePlaylistSp(liked=_liked(4)))
    assert "Liked Songs" in str(err.value) and "5" in str(err.value)


def test_playlist_endpoint_rejects_empty_or_missing_playlists_when_signed_in(app):
    client, _, tmp = app
    link = f"spotify:playlist:{PID}"
    with patch.object(spotify, "client", return_value=FakePlaylistSp(total=0)):
        res = client.post("/api/setup/playlist", json={"value": link}).json()
    assert not res["ok"] and "empty" in res["message"].lower()
    assert not read_env(str(tmp / ".env")).get("SEED_PLAYLIST_ID")
    with patch.object(spotify, "client", return_value=FakePlaylistSp(playlist=False)):
        res = client.post("/api/setup/playlist", json={"value": link}).json()
    assert not res["ok"] and "open" in res["message"].lower()
    with patch.object(spotify, "client", return_value=FakePlaylistSp(total=12)):
        res = client.post("/api/setup/playlist", json={"value": link}).json()
        assert res["ok"] and res["playlist"]["count"] == 12
    assert read_env(str(tmp / ".env"))["SEED_PLAYLIST_ID"] == PID


def test_liked_seed_endpoint_saves_the_new_playlist_as_seed(app):
    client, _, tmp = app
    sp = FakePlaylistSp(liked=_liked(8), total=8)
    with patch.object(spotify, "client", return_value=sp):
        res = client.post("/api/setup/playlist/from-liked", json={}).json()
    assert res["ok"] and "Liked Songs" in res["message"]
    assert read_env(str(tmp / ".env"))["SEED_PLAYLIST_ID"] == "new-seed"
    with patch.object(spotify, "client", return_value=None):
        assert not client.post("/api/setup/playlist/from-liked", json={}).json()["ok"]


def test_engine_spotify_builder_uses_pkce_for_new_apps(monkeypatch, tmp_path):
    from shuffle import paths
    from shuffle.engine import runner

    monkeypatch.chdir(tmp_path)  # don't read the repo's real .env
    monkeypatch.setattr(paths, "TOKEN_CACHE", str(tmp_path / ".cache"))
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "abcdef0123456789abcdef0123456789")
    monkeypatch.setenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:27182/callback")
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "")
    sp = runner.build_spotify()
    assert sp is not None and type(sp.auth_manager).__name__ == "SpotifyPKCE"
    monkeypatch.setenv("SPOTIFY_CLIENT_SECRET", "old-secret")
    sp = runner.build_spotify()
    assert sp is not None and type(sp.auth_manager).__name__ == "SpotifyOAuth"


def test_setup_page_offers_liked_songs_and_only_asks_for_a_client_id(app):
    client, _, _ = app
    html_text = client.get("/setup").text
    script = client.get("/setup/setup.js").text
    assert "playlist/from-liked" in script and "Build a seed from Liked Songs" in script
    assert "Client secret" in html_text and "Older app with a client secret" in html_text
    assert "local" in html_text and "127.0.0.1" in html_text
