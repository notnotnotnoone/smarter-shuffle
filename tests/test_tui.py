"""Terminal UI tests: drive the real Textual app against a real local server in a thread."""

from __future__ import annotations

import asyncio
import socket
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from textual.widgets import Button, Input, OptionList, Static

from shuffle.envfile import read_env, save_env
from shuffle.setup import state
from shuffle.tui.app import LIKED_ID, SetupApp
from shuffle.tui.client import Api
from shuffle.tui.launcher import _reachable, serve_in_thread
from shuffle.web import server

from test_setup import _liked, FakePKCEAuth, FakePlaylistSp

CID = "abcdef0123456789abcdef0123456789"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REDIRECT_URI",
                "SPOTIFY_REFRESH_TOKEN", "SEED_PLAYLIST_ID", "LASTFM_API_KEY",
                "DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID", "DISCORD_OWNER_ID"):
        monkeypatch.setenv(key, "")
    # Keep tests from touching the developer's real clipboard.
    with patch("shuffle.tui.app.write_clipboard", return_value=True), \
         patch("shuffle.tui.app.read_clipboard", return_value=""):
        yield


@contextmanager
def live_server(tmp_path):
    (tmp_path / "config.yaml").write_text("runtime: local\n", encoding="utf-8")
    engine = server.Engine(root=str(tmp_path), sp_factory=lambda: None)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    srv, thread = serve_in_thread(engine, port)
    api = Api(f"http://127.0.0.1:{port}")
    assert _reachable(api, timeout=5.0)
    try:
        yield api, tmp_path
    finally:
        srv.should_exit = True
        thread.join(timeout=5)


def _text(widget) -> str:
    rendered = widget.render()
    return str(rendered)


def test_tui_catches_clipboard_client_id_and_saves_it(tmp_path):
    clips = {"value": ""}
    with live_server(tmp_path) as (api, tmp), \
         patch("shuffle.tui.app.read_clipboard", side_effect=lambda: clips["value"]), \
         patch("shuffle.tui.app.webbrowser.open", return_value=True):
        async def scenario():
            app = SetupApp(api, open_browser=False, base_url=api.base_url)
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                assert app.page == "keys"
                # The redirect URI on the clipboard is not a Client ID: don't fill the field.
                clips["value"] = app.status["redirect_uri"]
                await app._tick()
                assert app.query_one("#client-id", Input).value == ""
                # A pasted typo is explained instead of saved.
                app.query_one("#client-id", Input).value = "nope"
                await app._save_keys()
                assert "32 letters" in _text(app.query_one("#keys-note"))
                assert app.status["done"]["keys"] is False
                # Copying the Client ID in the Spotify dashboard is caught automatically.
                app.query_one("#client-id", Input).value = ""
                clips["value"] = CID
                await app._tick()
                assert app.query_one("#client-id", Input).value == CID
                assert "clipboard" in _text(app.query_one("#keys-note")).lower()
                await app._save_keys()
                await pilot.pause(0.1)
                assert app.status["done"]["keys"] is True
                assert app.page == "signin"
                assert read_env(str(tmp / ".env"))["SPOTIFY_CLIENT_ID"] == CID
                # Legacy secret field is hidden until asked for.
                assert app.query_one("#client-secret", Input).display is False
                await app._toggle_secret()
                assert app.query_one("#client-secret", Input).display is True

        asyncio.run(scenario())


def test_tui_signin_opens_browser_and_paste_back_finishes(tmp_path):
    with live_server(tmp_path) as (api, tmp):
        save_env({"SPOTIFY_CLIENT_ID": CID}, str(tmp / ".env"))
        made = {}

        def make_fake(env, uri, oauth_state=None, **kwargs):
            made["auth"] = FakePKCEAuth(state=oauth_state)
            return made["auth"]

        opened = []

        async def scenario():
            app = SetupApp(api, open_browser=True, base_url=api.base_url)
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                assert app.page == "signin"
                with patch("shuffle.setup.spotify.oauth", side_effect=make_fake), \
                     patch("shuffle.tui.app.webbrowser.open",
                           side_effect=lambda url: opened.append(url) or True):
                    await app._start_signin()
                    await pilot.pause(0.1)
                    assert app._signin_awaiting is True
                    auth = made["auth"]
                    assert opened == [auth.url]
                    assert app.query_one("#signin-url", Static).display is True
                    assert "Waiting" in _text(app.query_one("#signin-note"))
                    state_value = parse_qs(urlparse(opened[0]).query)["state"][0]
                    # The browser couldn't reach the callback (say it ran on another machine),
                    # so the user pastes the address-bar URL back into the terminal instead.
                    app.query_one("#callback-url", Input).value = (
                        f"http://127.0.0.1:27182/callback?code=good&state={state_value}")
                    await app._finish_from_paste()
                    await pilot.pause(0.2)
                assert auth.exchanged == "good"
                assert app.status["done"]["signin"] is True
                assert app._signin_awaiting is False
                assert app.page == "playlist"
                assert read_env(str(tmp / ".env"))["SPOTIFY_REFRESH_TOKEN"] == "rt-new"

        asyncio.run(scenario())


def test_tui_bad_paste_and_waiting_finishes_via_polling(tmp_path):
    with live_server(tmp_path) as (api, tmp):
        save_env({"SPOTIFY_CLIENT_ID": CID}, str(tmp / ".env"))

        async def scenario():
            app = SetupApp(api, open_browser=False, base_url=api.base_url)
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                assert app.page == "signin"
                with patch("shuffle.setup.spotify.oauth",
                           side_effect=lambda env, uri, st=None, **k: FakePKCEAuth(state=st)):
                    # No browser is opened when open_browser=False; the link is shown instead.
                    await app._start_signin()
                    await pilot.pause(0.1)
                    url = _text(app.query_one("#signin-url"))
                    assert url.startswith("https://accounts.spotify.com/authorize")
                    assert "open the sign-in link" in _text(app.query_one("#signin-note")).lower()
                    # A forged or wrong link doesn't sign in and shows Spotify's complaint.
                    app.query_one("#callback-url", Input).value = "https://example.com/not-a-callback"
                    await app._finish_from_paste()
                    assert "callback" in _text(app.query_one("#signin-note")).lower()
                    app.query_one("#callback-url", Input).value = "http://127.0.0.1:27182/callback?code=x&state=forged"
                    await app._finish_from_paste()
                    assert "expired" in _text(app.query_one("#signin-note")).lower()
                    # Starting over, the browser tab finishes on its own: the poll notices.
                    await app._start_signin()
                    url2 = _text(app.query_one("#signin-url"))
                    st = parse_qs(urlparse(url2).query)["state"][0]
                    api.complete_callback(f"http://127.0.0.1:27182/callback?code=second&state={st}")
                    await app._tick()
                    await pilot.pause(0.1)
                    assert app.status["done"]["signin"] is True
                    assert app.page == "playlist"

        asyncio.run(scenario())


def test_tui_playlist_validation_liked_seed_and_launch(tmp_path):
    with live_server(tmp_path) as (api, tmp):
        save_env({"SPOTIFY_CLIENT_ID": CID, "SPOTIFY_REFRESH_TOKEN": "rt"}, str(tmp / ".env"))
        pl1, pl0 = "A" * 22, "B" * 22
        owned = [
            {"id": pl1, "name": "My Mix", "tracks": {"total": 42}, "images": []},
            {"id": pl0, "name": "Empty One", "tracks": {"total": 0}, "images": []},
        ]
        totals = {pl1: 42, pl0: 0}

        class FakeSp(FakePlaylistSp):
            def playlist(self, pid):
                if pid in totals:
                    return {"id": pid, "name": "known", "tracks": {"total": totals[pid]}, "images": []}
                return super().playlist(pid)

        sp = FakeSp(liked=_liked(12), owned=owned)

        async def scenario():
            with patch("shuffle.setup.spotify.client", return_value=sp):
                app = SetupApp(api, open_browser=False, base_url=api.base_url)
                async with app.run_test(size=(100, 36)) as pilot:
                    await pilot.pause(0.5)
                    assert app.page == "playlist"
                    listing = app.query_one("#playlist-list", OptionList)
                    assert listing.option_count == 3
                    assert listing.get_option_at_index(0).id == LIKED_ID
                    assert listing.get_option_at_index(1).id == pl1
                    # An empty playlist is refused with a helpful message.
                    await app._pick_playlist(pl0)
                    assert "empty" in _text(app.query_one("#playlist-note")).lower()
                    assert app.page == "playlist"
                    assert not read_env(str(tmp / ".env")).get("SEED_PLAYLIST_ID")
                    # The Liked Songs entry builds a private seed and advances.
                    await app._pick_playlist(LIKED_ID)
                    await pilot.pause(0.1)
                    assert sp.created == ("user-1", "Smarter Shuffle Seed", False)
                    assert read_env(str(tmp / ".env"))["SEED_PLAYLIST_ID"] == "new-seed"
                    assert app.page == "run"
                    assert app.status["done"]["playlist"] is True
                    # Search filters the picker.
                    listing_found = app.query_one("#playlist-filter", Input)
                    listing_found.value = "mix"
                    await pilot.pause(0.1)
                    assert listing.option_count == 1 and listing.get_option_at_index(0).id == pl1

        asyncio.run(scenario())


def test_tui_launch_enters_cockpit_and_extras_work(tmp_path):
    with live_server(tmp_path) as (api, tmp):
        save_env({"SPOTIFY_CLIENT_ID": CID, "SPOTIFY_REFRESH_TOKEN": "rt",
                  "SEED_PLAYLIST_ID": "37i9dQZF1DXcBWIGoYBM5M"}, str(tmp / ".env"))

        async def scenario():
            app = SetupApp(api, open_browser=False, base_url=api.base_url)
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.4)
                # Every required step is already done: land straight in the launch console.
                assert app.page == "cockpit"
                await app._poll_engine()
                await pilot.pause(0.4)
                await app._poll_engine()
                await pilot.pause(0.1)
                assert "this computer" in _text(app.query_one("#cockpit-status"))
                assert app._engine_start_attempted is True  # local listening starts by itself
                # No galaxy built here (no npm in CI): the button is hidden and (g) explains.
                assert app.query_one("#open-galaxy", Button).display is False
                await app.action_galaxy()
                await app.action_extras()
                assert app.page == "extras"
                assert "galaxy" in _text(app.query_one("#galaxy-status")).lower()
                await app.action_back()
                assert app.page == "cockpit"
                # Runtime switch writes config.yaml and swaps the run-page buttons.
                app.show_page("run")
                await app._switch_mode("modal")
                assert app.status["runtime"] == "modal"
                assert "runtime: modal" in (tmp / "config.yaml").read_text(encoding="utf-8")
                assert app.query_one("#deploy-cloud", Button).display is True
                assert app.query_one("#finish", Button).display is False
                await app._switch_mode("local")
                assert app.query_one("#finish", Button).display is True
                app.show_page("run")
                await app._finish_setup()
                await pilot.pause(0.2)
                assert app.page == "cockpit"
                # Quitting while local listening runs asks for a second press first.
                app._engine = {"engine_state": "running"}
                await app.action_quit()
                assert app._quit_hint_shown is True

        asyncio.run(scenario())


def test_tui_legacy_secret_field_can_be_revealed_and_saved(tmp_path):
    with live_server(tmp_path) as (api, tmp):
        async def scenario():
            app = SetupApp(api, open_browser=False, base_url=api.base_url)
            async with app.run_test(size=(100, 36)) as pilot:
                await pilot.pause(0.3)
                await app._toggle_secret()
                app.query_one("#client-id", Input).value = "legacy-client-id"
                app.query_one("#client-secret", Input).value = "legacy-secret"
                with patch("shuffle.setup.spotify.requests.post") as post:
                    post.return_value = type("R", (), {"status_code": 200, "ok": True})()
                    await app._save_keys()
                    await pilot.pause(0.1)
                env = read_env(str(tmp / ".env"))
                assert env["SPOTIFY_CLIENT_ID"] == "legacy-client-id"
                assert env["SPOTIFY_CLIENT_SECRET"] == "legacy-secret"
                assert app.page == "signin"
                # The secret is cleared from the field and hidden again.
                assert app.query_one("#client-secret", Input).value == ""
                assert app.query_one("#client-secret", Input).display is False

        asyncio.run(scenario())
