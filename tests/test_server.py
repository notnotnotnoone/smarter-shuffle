import json

import pytest
from fastapi.testclient import TestClient

from shuffle.web import server
from shuffle import store


class FakeSpotify:
    def __init__(self):
        self.queued = []

    def playlist_items(self, pid, limit=100, offset=0):
        items = [{"track": {"id": f"id{i}", "name": f"song{i}", "artists": [{"name": "art"}]}}
                 for i in range(8)]
        return {"items": items[offset:offset + limit], "next": None}

    def current_user_saved_tracks(self, limit=50, offset=0):
        return {"items": [], "next": None}


def fake_extract(title, artist, **kw):
    n = int(title[-1]) if title[-1].isdigit() else 0
    return {"master_vec": [1.0, n / 10, 0.0, 0.0]}


@pytest.fixture
def engine(tmp_path):
    eng = server.Engine(root=str(tmp_path), sp_factory=FakeSpotify, extract_fn=fake_extract)
    eng.save_config({"seed_playlist": "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
                     "client_id": "cid", "client_secret": "hush", "redirect_uri": "r"})
    return eng


@pytest.fixture
def client(engine):
    return TestClient(server.create_app(engine), base_url="http://127.0.0.1:27182")


def test_rebuild_then_galaxy_has_library_and_hides_secret(client):
    assert client.post("/api/galaxy/rebuild").status_code == 200
    data = client.get("/api/galaxy").json()
    assert len(data["tracks"]) == 8 and data["systems"]
    assert data["config"]["has_client_secret"] is True
    assert "hush" not in json.dumps(data)


def test_blank_secret_keeps_the_saved_one(client, engine):
    client.post("/api/config", json={"client_id": "new", "client_secret": ""})
    assert engine.config["client_secret"] == "hush" and engine.config["client_id"] == "new"


class PremiumBlockedSpotify:
    def _blocked(self, *args, **kwargs):
        raise RuntimeError("http status: 403, code: -1 - Active premium subscription required for the owner of the app.")

    playlist_items = current_user_saved_tracks = track = _blocked


def test_premium_block_stops_empty_galaxy_and_explains_it(tmp_path):
    eng = server.Engine(root=str(tmp_path), sp_factory=PremiumBlockedSpotify, extract_fn=fake_extract)
    eng.save_config({"seed_playlist": "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"})
    with pytest.raises(RuntimeError) as err:
        eng.rebuild()
    assert "Premium" in str(err.value) and "User Management" in str(err.value)
    assert any("Premium" in line for line in eng.logs)
    assert not any("Galaxy ready" in line for line in eng.logs)


def test_state_and_route(client):
    client.post("/api/galaxy/rebuild")
    assert client.get("/api/state").json()["engine_state"] == "idle"
    client.post("/api/flight-path", json={"system_ids": [0, 99]})
    assert client.get("/api/state").json()["route"] == {"active": True, "system_ids": [0], "step_idx": 0}
    client.delete("/api/flight-path")
    assert client.get("/api/state").json()["route"]["active"] is False


def test_socket_sends_snapshot_then_events(client, engine):
    with client:
        with client.websocket_connect("ws://127.0.0.1:27182/ws") as ws:
            assert ws.receive_json()["type"] == "state_snapshot"
            engine.on_grade("id1", -1.0, 4000)
            msg = ws.receive_json()
            assert msg["type"] == "reward_event"
            assert msg["payload"]["kind"] == "skip_ick" and msg["payload"]["at_ms"] == 4000


def test_decision_emits_candidates_and_new_planet(client, engine):
    client.post("/api/galaxy/rebuild")
    sent = []
    engine.broadcast = lambda kind, payload: sent.append((kind, payload))
    cand = {"yt_id": "y1", "title": "fresh9", "artist": "z", "score": 0.5,
            "cosine": 0.4, "yt_rank": 1.0, "novelty": 1.0}
    engine.on_decision([cand], cand, {"id": "sp9", "title": "fresh9", "artist": "z"},
                       {"wildcard": False, "top_pos": "song1", "score": 0.5, "yt_source": "song2"})
    kinds = dict(sent)
    assert kinds["queue_decision"]["chosen"]["track_id"] == "sp9"
    assert kinds["queue_decision"]["candidates"][0]["track_id"] == "sp9"
    assert kinds["planet_added"]["id"] == "sp9"


@pytest.mark.parametrize("headers", [{"origin": "http://evil.example"}, {"host": "evil.example"}])
def test_other_websites_cannot_drive_the_engine(client, headers):
    assert client.post("/api/engine/start", headers=headers).status_code in (400, 403)


def test_stub_vectors_are_dropped(tmp_path):
    db = str(tmp_path / "s.db")
    store.init_db(db)
    store.put_track_features(db, "stub", {"master_vec": [0.1] * 128})
    store.put_track_features(db, "real", {"master_vec": [0.1] * 512})
    store.drop_stub_features(db)
    assert store.get_track_features(db, "stub") is None and store.get_embedding(db, "stub") is None
    assert store.get_track_features(db, "real")
