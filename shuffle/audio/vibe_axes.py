"""Custom Vibe Axes: vector-math steering directions for any hyper-specific mood.

Given 10-15 positive seed songs (e.g. 'TikTok edits', '3AM highway drive') and
10-15 baseline/normal songs, computes a normalized concept direction:

    v_axis = normalize(mean(pos_vecs) - mean(neg_vecs))

Any song (even one released yesterday) can then be scored along that axis
via cosine similarity with zero scraping or extra API calls.
"""

from __future__ import annotations

import math


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return list(vec)
    return [x / norm for x in vec]


def compute_axis(pos_vecs: list[list[float]], neg_vecs: list[list[float]]) -> list[float] | None:
    """Compute normalized concept direction mean(pos) - mean(neg)."""
    if not pos_vecs:
        return None
    import numpy as np

    pos_mean = np.mean(np.array(pos_vecs, dtype=float), axis=0)
    if neg_vecs:
        neg_mean = np.mean(np.array(neg_vecs, dtype=float), axis=0)
        if neg_mean.shape == pos_mean.shape:
            diff = pos_mean - neg_mean
        else:
            diff = pos_mean
    else:
        diff = pos_mean
    return _l2_normalize(diff.tolist())


def score_on_axis(track_vec: list[float] | None, axis_vec: list[float] | None) -> float | None:
    """Return cosine projection in [-1.0, 1.0], or None if unavailable."""
    if not track_vec or not axis_vec or len(track_vec) != len(axis_vec):
        return None
    dot = sum(a * b for a, b in zip(track_vec, axis_vec))
    na = math.sqrt(sum(a * a for a in track_vec))
    nb = math.sqrt(sum(b * b for b in axis_vec))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


def score_active_axes(
    track_vec: list[float] | None,
    axes: dict[str, list[float]],
    sliders: dict[str, float] | None = None,
) -> float | None:
    """Weighted average score across active Custom Vibe Axes mapped to [0.0, 1.0].

    `sliders` maps axis_name -> dial weight (e.g. +1.0 boost, -1.0 avoid, 0.0 off).
    Returns None if no axes are active.
    """
    if not track_vec or not axes:
        return None
    total_w = 0.0
    weighted_sum = 0.0
    for name, axis_vec in axes.items():
        w = 1.0 if sliders is None else float(sliders.get(name, 0.0))
        if abs(w) <= 1e-9:
            continue
        raw = score_on_axis(track_vec, axis_vec)
        if raw is None:
            continue
        # Map signed projection [-1, 1] -> [0, 1] with slider sign applied.
        directed = raw if w >= 0 else -raw
        weighted_sum += abs(w) * (0.5 * (directed + 1.0))
        total_w += abs(w)
    if total_w <= 1e-9:
        return None
    return weighted_sum / total_w
