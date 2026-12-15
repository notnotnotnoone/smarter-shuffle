import json
import random


def test_dump_vectors_writes_xyz(tmp_path):
    from shuffle.galaxy import projection as galaxy

    rng = random.Random(7)
    tracks = [{"id": f"t{i}", "title": f"Song {i}", "artist": "A",
               "vector": [rng.uniform(-1, 1) for _ in range(128)]}
              for i in range(5)]
    p = str(tmp_path / "galaxy.json")
    galaxy.dump_vectors(tracks, p)
    data = json.load(open(p, encoding="utf-8"))
    assert len(data) == 5
    for d in data:
        assert isinstance(d["x"], float) and isinstance(d["y"], float) and isinstance(d["z"], float)


def test_dump_vectors_empty_writes_empty_list(tmp_path):
    from shuffle.galaxy import projection as galaxy

    p = str(tmp_path / "g.json")
    galaxy.dump_vectors([], p)
    assert json.load(open(p, encoding="utf-8")) == []
