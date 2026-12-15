from shuffle.cloud import runtime_client
from shuffle.web import server
from shuffle import store
from shuffle.config import AppConfig


def test_random_stand_in_vectors_are_never_cached(tmp_path, monkeypatch):
    db = str(tmp_path / "s.db")
    store.init_db(db)

    class Stub:
        def run(self, path, meta):
            return {"master_vec": [0.1] * 128}

    monkeypatch.setattr(runtime_client, "_get_local_pipeline", lambda cfg: Stub())
    monkeypatch.setattr(runtime_client.audio_fetch, "fetch_preview", lambda *a, **k: (None, None))
    runtime_client.extract_track("t", "a", db_path=db, cfg=AppConfig())
    assert store.get_track_features(db, "a - t") is None


class SP:
    def playlist_items(self, pid, limit=100, offset=0):
        return {"items": [{"track": {"id": f"i{n}", "name": f"s{n}"}} for n in range(6)]}

    def current_user_saved_tracks(self, limit=50, offset=0):
        return {"items": []}


def test_rebuild_says_when_positions_are_random(tmp_path):
    eng = server.Engine(root=str(tmp_path), sp_factory=SP,
                        extract_fn=lambda t, a: {"master_vec": [float(t[-1])] * 128})
    eng.save_config({"seed_playlist": "demo"})
    eng.rebuild()
    assert any("random" in line and "/setup" in line for line in eng.logs)
