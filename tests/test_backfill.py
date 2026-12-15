import json

from shuffle.galaxy import backfill


def test_backfill_maps_tracks_and_skips_failures(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def fake_extract(title, artist, **kw):
        if title == "bad":
            raise RuntimeError("no preview")
        return {"master_vec": [1.0, float(len(title)), 0.0, 0.0]}

    monkeypatch.setattr(backfill.runtime_client, "extract_track", fake_extract)
    tracks = [{"id": str(i), "title": t, "artist": "a"}
              for i, t in enumerate(["one", "bad", "three"])]
    assert backfill.backfill(tracks, db_path="s.db", galaxy_path="g.json") == 2
    assert len(json.loads((tmp_path / "g.json").read_text())) == 2
