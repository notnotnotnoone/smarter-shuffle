"""Galaxy projection: track vectors -> 3D points for galaxy.json.

Galaxy reads galaxy.json only; this is the sole writer of vector
positions. UMAP if installed, else PCA, else random fallback.
Never raises: on total failure writes [].
"""



def dump_vectors(tracks, path: str = "galaxy.json"):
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
        if n >= 2:
            try:
                import umap

                pts = umap.UMAP(
                    n_components=3,
                    n_neighbors=min(max(n - 1, 2), 15),
                    min_dist=0.1,
                    random_state=42,
                ).fit_transform(X)
            except Exception:
                pts = None
        if pts is None and n >= 2:
            try:
                Xc = X - X.mean(axis=0)
                U, S, _ = np.linalg.svd(Xc, full_matrices=False)
                k = min(3, U.shape[1])
                P = U[:, :k] * S[:k]
                if k < 3:
                    P = np.hstack([P, np.zeros((n, 3 - k))])
                pts = P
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
