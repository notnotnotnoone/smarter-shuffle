import pytest
from fastapi.testclient import TestClient

import server


class _Engine:
    clients: set = set()

    def state(self):
        return {}


@pytest.fixture
def ui(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "a.js").write_text("x")
    (tmp_path / "index.html").write_text("<html>app</html>")
    return TestClient(server.create_app(_Engine(), dist_dir=str(tmp_path)), base_url="http://127.0.0.1")


def test_serves_built_ui_and_spa_routes(ui):
    assert "app" in ui.get("/").text
    assert "app" in ui.get("/playground").text
    assert ui.get("/assets/a.js").text == "x"


def test_unknown_api_path_is_404_not_the_page(ui):
    assert ui.get("/api/nope").status_code == 404


def test_cannot_read_files_outside_dist(ui):
    assert "app" in ui.get("/..%2f..%2fetc/passwd").text


def test_startup_report_guides_the_user():
    msg = "\n".join(server.startup_report({}, has_ui=False))
    assert "setup_wizard.py" in msg and "npm run build" in msg
    ok = "\n".join(server.startup_report(
        {"SPOTIFY_CLIENT_ID": "a", "SPOTIFY_CLIENT_SECRET": "b", "SPOTIFY_REFRESH_TOKEN": "c", "SEED_PLAYLIST_ID": "d"}, True))
    assert "Spotify is configured" in ok and "127.0.0.1:8787" in ok
