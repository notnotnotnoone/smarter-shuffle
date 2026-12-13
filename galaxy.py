"""Galaxy projection: Master Vector blending + persistent 3D UMAP -> galaxy.json.

Galaxy reads galaxy.json only; this is the sole writer of vector
positions. UMAP if installed, else PCA, else random fallback.
Persists fitted UMAP model so new tracks can be projected via
umap_model.transform() without scrambling existing coordinates.
"""

import json
import math
import os
import pickle
from typing import Any


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [float(x / norm) for x in vec]


def blend_master_vector(
    audio_vec: list[float] | None,
    text_vec: list[float] | None = None,
    audio_weight: float = 0.75,
    text_weight: float = 0.25,
) -> list[float]:
    """Blend audio and critic-text vectors into one L2-normalized Master Vector."""
    if audio_vec and text_vec and len(audio_vec) == len(text_vec):
        total = (audio_weight + text_weight) or 1.0
        aw = audio_weight / total
        tw = text_weight / total
        blended = [aw * a + tw * t for a, t in zip(audio_vec, text_vec)]
        return _l2_normalize(blended)
    if audio_vec:
        return _l2_normalize(list(audio_vec))
    if text_vec:
        return _l2_normalize(list(text_vec))
    return []


def _pca_3d(X):
    import numpy as np

    n = len(X)
    Xc = X - X.mean(axis=0)
    U, S, _ = np.linalg.svd(Xc, full_matrices=False)
    k = min(3, U.shape[1])
    P = U[:, :k] * S[:k]
    if k < 3:
        P = np.hstack([P, np.zeros((n, 3 - k))])
    return P


def fit_and_save_galaxy(
    tracks: list[dict[str, Any]],
    galaxy_path: str = "galaxy.json",
    umap_path: str | None = "umap_model.pkl",
) -> list[dict[str, Any]]:
    """Fit 3D UMAP (or PCA/random fallback), persist model, and write galaxy.json."""
    tracks = list(tracks or [])
    if not tracks:
        try:
            with open(galaxy_path, "w", encoding="utf-8") as f:
                json.dump([], f)
        except Exception:
            pass
        return []

    try:
        import numpy as np

        X = np.array([list(t.get("master_vec") or t["vector"]) for t in tracks], dtype=float)
        n = len(tracks)
        pts = None
        fitted_umap = None
        if n >= 2:
            try:
                import umap  # type: ignore

                fitted_umap = umap.UMAP(
                    n_components=3,
                    n_neighbors=min(max(n - 1, 2), 15),
                    min_dist=0.1,
                    random_state=42,
                )
                pts = fitted_umap.fit_transform(X)
            except Exception:
                fitted_umap = None
                pts = None

        if fitted_umap is not None and umap_path:
            try:
                with open(umap_path, "wb") as mf:
                    pickle.dump(fitted_umap, mf)
            except Exception:
                pass

        if pts is None and n >= 2:
            try:
                pts = _pca_3d(X)
            except Exception:
                pts = None

        if pts is None:
            import random as _r

            rng = _r.Random(42)
            pts = np.array([[rng.uniform(-1, 1) for _ in range(3)] for _ in range(n)])

        out = []
        for t, (x, y, z) in zip(tracks, pts.tolist()):
            entry = {
                "id": t.get("id") or t.get("track_id"),
                "title": t.get("title", ""),
                "artist": t.get("artist", ""),
                "x": float(x),
                "y": float(y),
                "z": float(z),
            }
            if t.get("dsp"):
                entry["bpm"] = t["dsp"].get("bpm")
                entry["key"] = t["dsp"].get("key")
            if t.get("tiktok_canary"):
                entry["edit_score"] = t["tiktok_canary"].get("canary_score")
            out.append(entry)

        with open(galaxy_path, "w", encoding="utf-8") as f:
            json.dump(out, f)
        return out
    except Exception:
        try:
            with open(galaxy_path, "w", encoding="utf-8") as f:
                json.dump([], f)
        except Exception:
            pass
        return []


def project_new_track(
    master_vec: list[float],
    umap_path: str = "umap_model.pkl",
) -> list[float] | None:
    """Project a single new track's Master Vector into existing 3D UMAP space."""
    if not master_vec or not umap_path or not os.path.exists(umap_path):
        return None
    try:
        import numpy as np

        with open(umap_path, "rb") as mf:
            model = pickle.load(mf)
        pt = model.transform(np.array([master_vec], dtype=float))[0]
        return [float(pt[0]), float(pt[1]), float(pt[2])]
    except Exception:
        return None


def dump_vectors(tracks, path: str = "galaxy.json"):
    """Backward-compatible entry point for existing callers/tests."""
    fit_and_save_galaxy(list(tracks or []), galaxy_path=path, umap_path=None)
