"""Turn embedded tracks into the galaxy the frontend draws (spec 6 and 11).

Clustering and orbit distances use the full vectors; the 3D projection is only
used to decide where each system sits and which way each planet points.
"""

import json
import os
import tempfile
from collections import Counter

import numpy as np

from shuffle.galaxy import projection as galaxy

MIN_TRACKS = 5
SINGLE_SYSTEM_MAX = 20
PLANET_LIMIT = 40
COMET_RATIO = 1.08   # second-nearest centroid within 8% of the nearest
SPREAD = 18.0        # world units; matches the scale of the playground data
HUES = 6


def _unit(x):
    n = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.where(n == 0, 1, n)


def _k(n: int) -> int:
    return 1 if n <= SINGLE_SYSTEM_MAX else int(np.clip(round((n / 2) ** 0.5), 2, 8))


def _project(tracks) -> np.ndarray:
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "g.json")
        galaxy.dump_vectors(tracks, path)
        with open(path, encoding="utf-8") as f:
            pts = {p["id"]: (p["x"], p["y"], p["z"]) for p in json.load(f)}
    xyz = np.array([pts.get(t["id"], (0, 0, 0)) for t in tracks], dtype=float)
    xyz -= xyz.mean(axis=0)
    return xyz * (SPREAD / (np.abs(xyz).max() or 1))


def _separate(centers: np.ndarray, sizes: list) -> np.ndarray:
    """Push overlapping systems apart."""
    out = centers.copy()
    for _ in range(200):
        moved = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                delta = out[j] - out[i]
                dist = np.linalg.norm(delta)
                need = (sizes[i] + sizes[j]) * 1.15
                if dist < need - 1e-6:
                    way = delta / dist if dist > 1e-9 else np.eye(3)[(i + j) % 3]
                    push = way * (need - dist) / 2
                    out[i] -= push
                    out[j] += push
                    moved = True
        if not moved:
            break
    return out


def usable(tracks) -> list:
    """Tracks whose vector has the library's most common dimension."""
    have = [t for t in tracks if t.get("vector")]
    if not have:
        return []
    dim = Counter(len(t["vector"]) for t in have).most_common(1)[0][0]
    return [t for t in have if len(t["vector"]) == dim]


def build(tracks) -> dict:
    tracks = usable(tracks)
    if len(tracks) < MIN_TRACKS:
        return {"tracks": [], "systems": []}
    vecs = _unit(np.array([t["vector"] for t in tracks], dtype=float))
    k = _k(len(tracks))
    if k == 1:
        labels = np.zeros(len(tracks), dtype=int)
    else:
        from sklearn.cluster import KMeans
        labels = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(vecs)
    labels = np.unique(labels, return_inverse=True)[1]  # drop empty clusters
    count = int(labels.max()) + 1
    centroids = _unit(np.array([vecs[labels == s].mean(axis=0) for s in range(count)]))
    xyz = _project(tracks)

    stars, members_by_system = [], []
    for s in range(count):
        members = np.where(labels == s)[0]
        sims = vecs[members] @ vecs[members].T
        stars.append(int(members[sims.sum(axis=1).argmax()]))  # medoid
        members_by_system.append(members)
    sizes = [1.2 + 0.32 * len(m) ** 0.5 for m in members_by_system]
    centers = _separate(xyz[stars], sizes)
    nearness = 1 - vecs @ centroids.T

    out_tracks: list = [None] * len(tracks)
    systems = []
    for s, members in enumerate(members_by_system):
        star = stars[s]
        dist = np.clip(1 - vecs[members] @ vecs[star], 0, None)
        dist[members == star] = 0
        orbit = dist / (dist.max() or 1)
        shift = centers[s] - xyz[star]
        order = [int(i) for i in members[np.argsort(orbit)] if i != star]
        for i, r in zip(members, orbit):
            i = int(i)
            t = tracks[i]
            pos = xyz[i] + shift
            item = {"id": t["id"], "title": t["title"], "artist": t["artist"],
                    "x": float(pos[0]), "y": float(pos[1]), "z": float(pos[2]),
                    "system_id": s, "orbit_r": round(float(r), 4), "role": "planet"}
            if i == star:
                item["role"] = "star"
            else:
                near = np.argsort(nearness[i])[:2]
                if count > 1 and nearness[i][near[1]] <= nearness[i][near[0]] * COMET_RATIO:
                    item["role"] = "comet"
                    item["comet_systems"] = [int(near[0]), int(near[1])]
                elif order.index(i) >= PLANET_LIMIT:
                    item["role"] = "belt"
            out_tracks[i] = item
        head = tracks[star]
        systems.append({"id": s, "star_track_id": head["id"],
                        "label": f"{head['title']} — {head['artist']}",
                        "hue_index": s % HUES, "size": round(sizes[s], 3),
                        "x": float(centers[s][0]), "y": float(centers[s][1]),
                        "z": float(centers[s][2])})
    return {"tracks": out_tracks, "systems": systems}


def place(track: dict, model: dict, vectors: dict):
    """A planet for a newly picked song in the system whose star it is closest to."""
    vec = np.array(track["vector"], dtype=float)
    stars = [(s, vectors.get(s["star_track_id"])) for s in model["systems"]]
    stars = [(s, _unit(np.array(v, dtype=float))) for s, v in stars if v and len(v) == len(vec)]
    if not stars:
        return None
    vec = _unit(vec)
    system, star = max(stars, key=lambda pair: float(vec @ pair[1]))
    far = max((1 - float(_unit(np.array(vectors[t["id"]], dtype=float)) @ star)
               for t in model["tracks"]
               if t["system_id"] == system["id"] and t["id"] in vectors), default=0)
    orbit = min(1.0, max(0.0, (1 - float(vec @ star)) / far)) if far > 0 else 0.5
    return {"id": track["id"], "title": track["title"], "artist": track["artist"],
            "x": system["x"], "y": system["y"], "z": system["z"],
            "system_id": system["id"], "orbit_r": round(orbit, 4), "role": "planet"}
