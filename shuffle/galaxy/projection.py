"""Galaxy projection: track vectors -> 3D points for galaxy.json.

Galaxy reads galaxy.json only; this is the sole writer of vector
positions. UMAP if installed, else PCA, else random fallback.
Never raises: on total failure writes [].
"""



def dump_vectors(tracks, path: str = "galaxy.json", model_path: str | None = None):
    import json

    tracks = list(tracks or [])
    if not tracks:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump([], f)
        except Exception:
            pass
        return
    try:
        import numpy as np

        X = np.array([list(t["vector"]) for t in tracks], dtype=float)
        n = len(tracks)
        pts = None
        fitted_model = None
        if n >= 2:
            try:
                import umap

                fitted_model = umap.UMAP(
                    n_components=3,
                    n_neighbors=min(max(n - 1, 2), 15),
                    min_dist=0.1,
                    random_state=42,
                )
                pts = fitted_model.fit_transform(X)
                if model_path:
                    _save_model(fitted_model, model_path)
            except Exception:
                pts = None
                fitted_model = None
        if pts is None and n >= 2:
            try:
                Xc = X - X.mean(axis=0)
                U, S, Vt = np.linalg.svd(Xc, full_matrices=False)
                k = min(3, U.shape[1])
                P = U[:, :k] * S[:k]
                if k < 3:
                    P = np.hstack([P, np.zeros((n, 3 - k))])
                pts = P
                if model_path:
                    _save_model({"kind": "pca", "mean": X.mean(axis=0), "components": Vt[:k]}, model_path)
            except Exception:
                pts = None
        if pts is None:
            import random as _r

            rng = _r.Random(42)
            pts = np.array([[rng.uniform(-1, 1) for _ in range(3)] for _ in range(n)])
        out = []
        for t, (x, y, z) in zip(tracks, pts.tolist()):
            out.append({
                "id": t.get("id"),
                "title": t.get("title", ""),
                "artist": t.get("artist", ""),
                "x": float(x),
                "y": float(y),
                "z": float(z),
            })
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f)
    except Exception:
        try:
            import json as _j

            with open(path, "w", encoding="utf-8") as f:
                _j.dump([], f)
        except Exception:
            pass


def _save_model(model, model_path: str) -> None:
    try:
        import pickle

        with open(model_path, "wb") as f:
            pickle.dump(model, f)
    except Exception:
        pass


def transform_new_track(vector: list[float], model_path: str) -> tuple[float, float, float] | None:
    """Drop a newly embedded track into an existing 3D galaxy without refitting."""
    try:
        import pickle
        import numpy as np

        with open(model_path, "rb") as f:
            model = pickle.load(f)
        arr = np.array([list(vector)], dtype=float)
        if isinstance(model, dict) and model.get("kind") == "pca":
            centered = arr - model["mean"]
            proj = centered @ model["components"].T
            coords = proj[0].tolist()
            while len(coords) < 3:
                coords.append(0.0)
            return float(coords[0]), float(coords[1]), float(coords[2])
        proj = model.transform(arr)[0].tolist()
        return float(proj[0]), float(proj[1]), float(proj[2])
    except Exception:
        return None
