"""Custom Vibe Axes: steering vectors computed from positive/negative seed tracks."""

import math
from typing import Iterable


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [float(x / norm) for x in vec]


def _mean_vec(vecs: list[list[float]]) -> list[float]:
    dim = len(vecs[0])
    out = [0.0] * dim
    for v in vecs:
        for i, val in enumerate(v):
            out[i] += float(val)
    n = float(len(vecs))
    return [x / n for x in out]


def compute_vibe_axis(
    pos_vecs: Iterable[list[float]],
    neg_vecs: Iterable[list[float]] = (),
) -> list[float]:
    """Compute v_axis = normalize(mean(pos_vecs) - mean(neg_vecs))."""
    pos = [list(v) for v in pos_vecs if v]
    neg = [list(v) for v in neg_vecs if v]
    if not pos:
        return []
    pos_mean = _mean_vec(pos)
    if neg:
        neg_mean = _mean_vec(neg)
        diff = [p - n for p, n in zip(pos_mean, neg_mean)]
    else:
        diff = pos_mean
    return _normalize(diff)


def score_vibe_axis(track_vec: list[float], axis_vec: list[float]) -> float:
    """Cosine/dot similarity of a track vector along a vibe axis, in [-1, 1]."""
    if not track_vec or not axis_vec or len(track_vec) != len(axis_vec):
        return 0.0
    dot = sum(a * b for a, b in zip(track_vec, axis_vec))
    na = math.sqrt(sum(a * a for a in track_vec)) or 1.0
    nb = math.sqrt(sum(b * b for b in axis_vec)) or 1.0
    return float(dot / (na * nb))
