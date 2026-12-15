"""Brain: session magnet + fused ranking with OG anchor and chaos pick.

Global constraints: never block the queue; no LLM. This module is pure
math over vectors from embed.get_vector — cosine similarity, weighted
fuse of session/long-term/OG vectors, and an epsilon-greedy chaos pick.
"""

import math
import random


def cosine(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1
    nb = math.sqrt(sum(x * x for x in b)) or 1
    return dot / (na * nb)


def build_session_vec(pos, neg):
    import numpy as np
    if not pos:
        if neg:
            return (-0.3 * np.mean(neg, axis=0)).tolist()
        return [0.0] * 128
    pa = np.mean(pos, axis=0)
    na = np.mean(neg, axis=0) if neg else 0
    return (0.6 * pa - 0.3 * na).tolist() if neg else pa.tolist()


def _align_dim(vec, target_dim: int):
    """Resize an all-zero fallback vector to target_dim; pass matching vectors through."""
    if len(vec) == target_dim:
        return vec
    if all(v == 0.0 for v in vec):
        return [0.0] * target_dim
    if len(vec) > target_dim:
        return list(vec[:target_dim])
    return list(vec) + [0.0] * (target_dim - len(vec))


def blend_final(session, longtime, og):
    import numpy as np
    vecs = [session, longtime, og]
    # Prefer the dimension of any non-zero vector (e.g. 512-d CLAP vs 128-d zero fallback).
    non_zero_dims = [len(v) for v in vecs if v and any(x != 0.0 for x in v)]
    dim = non_zero_dims[0] if non_zero_dims else max((len(v) for v in vecs if v), default=128)
    s = np.array(_align_dim(session, dim), dtype=float)
    l = np.array(_align_dim(longtime, dim), dtype=float)
    o = np.array(_align_dim(og, dim), dtype=float)
    return (0.6 * s + 0.25 * l + 0.15 * o).tolist()


def score_candidate(cand_vec, session_vec, yt_rank: float, novelty: float) -> float:
    return 0.6 * cosine(cand_vec, session_vec) + 0.3 * yt_rank + 0.1 * novelty


def dsp_flow_score(cur_dsp: dict | None, cand_dsp: dict | None) -> float | None:
    """Score transition smoothness from BPM (including half/double-time) and key.

    Returns a float in [0.0, 1.0], or None if either side lacks DSP data.
    """
    if not cur_dsp or not cand_dsp:
        return None
    b1 = cur_dsp.get("bpm")
    b2 = cand_dsp.get("bpm")
    if not b1 or not b2 or b1 <= 0 or b2 <= 0:
        return None
    # Allow half-time / double-time transitions (e.g. 70 BPM <-> 140 BPM).
    diffs = [abs(b1 - b2), abs(b1 - 2.0 * b2), abs(2.0 * b1 - b2)]
    min_diff = min(diffs)
    bpm_score = max(0.0, 1.0 - (min_diff / max(20.0, b1 * 0.35)))

    k1 = (cur_dsp.get("musical_key") or "").strip().lower()
    k2 = (cand_dsp.get("musical_key") or "").strip().lower()
    if k1 and k2 and k1 != "unknown" and k2 != "unknown":
        key_score = 1.0 if k1 == k2 else (0.7 if k1.split()[0] == k2.split()[0] else 0.4)
        return 0.75 * bpm_score + 0.25 * key_score
    return bpm_score


def stem_similarity(
    target_stems: dict[str, list[float]] | None,
    cand_stems: dict[str, list[float]] | None,
    stem_weights: dict[str, float] | None = None,
) -> float | None:
    """Weighted cosine similarity across shared HTDemucs stems (drums/bass/vocals/other)."""
    if not target_stems or not cand_stems:
        return None
    total_w = 0.0
    total_s = 0.0
    for name, tvec in target_stems.items():
        cvec = cand_stems.get(name)
        if not tvec or not cvec:
            continue
        w = 1.0 if stem_weights is None else float(stem_weights.get(name, 1.0))
        if w <= 0:
            continue
        total_s += w * cosine(tvec, cvec)
        total_w += w
    if total_w <= 1e-9:
        return None
    return total_s / total_w


def rerank_candidate(
    signals: dict[str, float | None],
    base_weights: dict[str, float],
    skip_penalty: float = 0.0,
) -> float:
    """Self-healing weighted reranker: re-normalizes across only active non-None signals.

    Active Weight_i = w_i / sum(w_j for j in available)
    Prevents NaN explosions when Demucs, Flamingo, DSP, or Vibe Axes are toggled off.
    """
    active: list[tuple[float, float]] = []
    for key, w in base_weights.items():
        val = signals.get(key)
        if val is None or w <= 0:
            continue
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            continue
        active.append((float(val), float(w)))
    if not active:
        return -float(skip_penalty)
    weight_sum = sum(w for _, w in active)
    score = sum(val * (w / weight_sum) for val, w in active)
    return score - float(skip_penalty)


def pick_with_chaos(scored: list[dict], chaos: float = 0.2):
    if not scored:
        return None
    scored = sorted(scored, key=lambda x: x["score"], reverse=True)
    if random.random() < chaos and len(scored) > 5:
        return random.choice(scored[5:15])
    return scored[0]
