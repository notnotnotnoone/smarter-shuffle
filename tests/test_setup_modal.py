import builtins

import setup_modal as sm

PID = "37i9dQZF1DXcBWIGoYBM5M"


def test_playlist_id_accepts_link_uri_and_bare_id():
    for text in (f"https://open.spotify.com/playlist/{PID}?si=abc",
                 f"spotify:playlist:{PID}", f" {PID} "):
        assert sm.playlist_id(text) == PID
    assert sm.playlist_id("https://open.spotify.com/track/" + PID) is None


def test_save_env_keeps_other_lines(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# mine\nA=1\nB=2\n", encoding="utf-8")
    sm.save_env({"B": "3", "C": "4"}, str(env))
    assert env.read_text(encoding="utf-8") == "# mine\nA=1\nB=3\nC=4\n"


def test_full_setup_asks_only_for_missing_then_deploys(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("SPOTIFY_CLIENT_ID=id\nSPOTIFY_CLIENT_SECRET=sec\n", encoding="utf-8")
    monkeypatch.setattr(sm, "ENV_PATH", str(env))
    monkeypatch.setattr(sm, "read_env", lambda path=str(env): sm_read(path))
    monkeypatch.setattr(sm, "save_env", lambda u, path=str(env): sm_save(u, path))
    monkeypatch.setattr(sm, "has_modal", lambda: True)
    monkeypatch.setattr(sm, "modal_logged_in", lambda: True)
    monkeypatch.setattr(sm, "spotify_refresh_token", lambda e: "tok")
    calls = []
    monkeypatch.setattr(sm, "modal_cli", lambda *a: calls.append(a[0]))
    answers = iter(["not a link", PID, ""])
    monkeypatch.setattr(builtins, "input", lambda *_: next(answers))

    sm.run_setup()

    saved = sm_read(str(env))
    assert saved["SEED_PLAYLIST_ID"] == PID
    assert saved["SPOTIFY_REFRESH_TOKEN"] == "tok"
    assert calls == ["secret", "deploy"]


sm_read, sm_save = sm.read_env, sm.save_env
