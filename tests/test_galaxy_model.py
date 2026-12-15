import math
import random

from shuffle.galaxy import model as gm


def lib(groups=3, per=10, dim=8):
    rng = random.Random(1)
    out = []
    for g in range(groups):
        for i in range(per):
            vec = [rng.gauss(0, 0.05) for _ in range(dim)]
            vec[g] += 1.0
            out.append({"id": f"g{g}-{i}", "title": f"t{i}", "artist": f"a{g}", "vector": vec})
    return out


def test_fewer_than_five_tracks_is_empty():
    assert gm.build(lib(1, 4)) == {"tracks": [], "systems": []}


def test_small_library_is_one_system():
    assert len(gm.build(lib(1, 12))["systems"]) == 1


def test_clusters_have_one_star_each_and_normalized_orbits():
    g = gm.build(lib(3, 20))
    assert 2 <= len(g["systems"]) <= 8
    assert len(g["tracks"]) == 60
    for system in g["systems"]:
        members = [t for t in g["tracks"] if t["system_id"] == system["id"]]
        stars = [t for t in members if t["role"] == "star"]
        assert [t["id"] for t in stars] == [system["star_track_id"]]
        assert stars[0]["orbit_r"] == 0
        assert max(t["orbit_r"] for t in members) <= 1.0
    assert all("vector" not in t for t in g["tracks"])


def test_systems_do_not_overlap():
    systems = gm.build(lib(3, 20))["systems"]
    for i, a in enumerate(systems):
        for b in systems[i + 1:]:
            gap = math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"]))
            assert gap >= a["size"] + b["size"]


def test_new_track_joins_nearest_system():
    tracks = lib(3, 20)
    g = gm.build(tracks)
    vectors = {t["id"]: t["vector"] for t in tracks}
    new = gm.place({"id": "n", "title": "n", "artist": "n", "vector": tracks[25]["vector"]}, g, vectors)
    home = next(t for t in g["tracks"] if t["id"] == tracks[25]["id"])["system_id"]
    assert new["system_id"] == home and new["role"] == "planet" and 0 <= new["orbit_r"] <= 1
