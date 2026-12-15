import json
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


def test_saving_keys_never_echoes_the_secret(app):
    client, engine, tmp = app
    with patch.object(spotify.requests, "post", return_value=_resp(200, {"access_token": "t"})):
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
