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


def test_setup_modal_main_delegates_to_the_wizard(monkeypatch):
    import sys

    import setup_wizard

    seen = {}
    monkeypatch.setattr(setup_wizard, "main", lambda: seen.update(argv=list(sys.argv)))
    monkeypatch.setattr(sys, "argv", ["setup_modal.py"])
    sm.main()
    assert seen["argv"][1:] == ["--mode", "modal"]
