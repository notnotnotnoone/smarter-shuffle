"""Brain: session magnet, Two-Stage Retrieve->Rerank DJ, and self-healing weights.

Global constraints: never block the queue; pure math over extracted vectors
and metadata. Supports dynamic weight re-normalization when pipeline
modules (demucs, dsp, vibe_axes, tiktok_canary) are toggled off.
"""

import math
import random
from typing import Any

import vibe_axes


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
        return neg[0] if neg else [0.0] * 128
    pa = np.mean(pos, axis=0)
    na = np.mean(neg, axis=0) if neg else 0
    return (0.6 * pa - 0.3 * na).tolist() if neg else pa.tolist()


def blend_final(session, longtime, og):
    import numpy as np

    return (0.6 * np.array(session) + 0.25 * np.array(longtime) + 0.15 * np.array(og)).tolist()


def score_candidate(cand_vec, session_vec, yt_rank: float, novelty: float) -> float:
    return 0.6 * cosine(cand_vec, session_vec) + 0.3 * yt_rank + 0.1 * novelty


def pick_with_chaos(scored: list[dict], chaos: float = 0.2):
    if not scored:
        return None
    scored = sorted(scored, key=lambda x: x["score"], reverse=True)
    if random.random() < chaos and len(scored) > 5:
        return random.choice(scored[5:15])
    return scored[0]


def retrieve_candidates(
    query_vec: list[float],
    track_rows: list[dict[str, Any]],
    top_k: int = 50,
    exclude_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Stage 1: Retrieve top-K nearest neighbors in full Master Vector space."""
    if not query_vec or not track_rows:
        return []
    excluded = exclude_ids or set()
    scored: list[tuple[float, dict[str, Any]]] = []
    for row in track_rows:
        tid = row.get("track_id") or row.get("id")
        if tid in excluded:
            continue
        vec = row.get("master_vec") or row.get("audio_vec")
        if not vec:
            continue
        sim = cosine(vec, query_vec)
        scored.append((sim, {**row, "_galaxy_sim": sim}))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def _stem_similarity(cand_stems: dict | None, target_stems: dict | None) -> float | None:
    if not cand_stems or not target_stems:
        return None
    sims = []
    for stem, cvec in cand_stems.items():
        tvec = target_stems.get(stem)
        if cvec and tvec:
            sims.append(cosine(cvec, tvec))
    if not sims:
        return None
    return sum(sims) / len(sims)


def _dsp_flow_score(cand_dsp: dict | None, target_dsp: dict | None) -> float | None:
    if not cand_dsp or not target_dsp:
        return None
    cbpm = cand_dsp.get("bpm")
    tbpm = target_dsp.get("bpm")
    if not cbpm or not tbpm:
        return None
    # Allow half-time / double-time BPM matching cleanly
    diffs = [abs(cbpm - tbpm), abs(cbpm * 2 - tbpm), abs(cbpm - tbpm * 2)]
    min_diff = min(diffs)
    bpm_score = max(0.0, 1.0 - (min_diff / 30.0))
    key_bonus = 0.15 if cand_dsp.get("key") and cand_dsp.get("key") == target_dsp.get("key") else 0.0
    return min(1.0, bpm_score + key_bonus)


def normalize_active_weights(
    base_weights: dict[str, float],
    active_signals: dict[str, bool],
) -> dict[str, float]:
    """Self-healing weight normalizer: w_i / sum(w_j for j in enabled)."""
    enabled = {k: float(v) for k, v in base_weights.items() if active_signals.get(k) and v > 0}
    total = sum(enabled.values())
    if total <= 0:
        return {}
    return {k: v / total for k, v in enabled.items()}


def rerank_candidates(
    candidates: list[dict[str, Any]],
    query_vec: list[float],
    target_meta: dict[str, Any] | None = None,
    base_weights: dict[str, float] | None = None,
    pipeline_cfg: Any = None,
    active_vibe_axis: list[float] | None = None,
    skip_penalties: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """Stage 2 (The DJ): Rerank retrieved candidates with self-healing weights."""
    if not candidates:
        return []
    weights_cfg = base_weights or {
        "galaxy_proximity": 0.45,
        "stem_match": 0.20,
        "dsp_flow": 0.15,
        "vibe_axis": 0.20,
    }
    target_meta = target_meta or {}
    skip_penalties = skip_penalties or {}
    target_stems = target_meta.get("stem_vecs")
    target_dsp = target_meta.get("dsp")

    mulan_on = getattr(pipeline_cfg, "mulan", True) if pipeline_cfg else True
    demucs_on = getattr(pipeline_cfg, "demucs", False) if pipeline_cfg else True
    dsp_on = getattr(pipeline_cfg, "dsp", True) if pipeline_cfg else True
    vibe_on = getattr(pipeline_cfg, "vibe_axes", True) if pipeline_cfg else True
    canary_on = getattr(pipeline_cfg, "tiktok_canary", True) if pipeline_cfg else True

    out: list[dict[str, Any]] = []
    for cand in candidates:
        cvec = cand.get("master_vec") or cand.get("audio_vec")
        gal_sim = cand.get("_galaxy_sim")
        if gal_sim is None:
            gal_sim = cosine(cvec, query_vec) if (mulan_on and cvec and query_vec) else None

        stem_sim = _stem_similarity(cand.get("stem_vecs"), target_stems) if demucs_on else None
        dsp_sim = _dsp_flow_score(cand.get("dsp"), target_dsp) if dsp_on else None

        vibe_sim = None
        if vibe_on and active_vibe_axis and cvec:
            vibe_sim = vibe_axes.score_vibe_axis(cvec, active_vibe_axis)
        elif canary_on and cand.get("tiktok_canary"):
            vibe_sim = cand["tiktok_canary"].get("canary_score")

        signals = {
            "galaxy_proximity": gal_sim is not None,
            "stem_match": stem_sim is not None,
            "dsp_flow": dsp_sim is not None,
            "vibe_axis": vibe_sim is not None,
        }
        norm_w = normalize_active_weights(weights_cfg, signals)

        score = 0.0
        if "galaxy_proximity" in norm_w and gal_sim is not None:
            score += norm_w["galaxy_proximity"] * gal_sim
        if "stem_match" in norm_w and stem_sim is not None:
            score += norm_w["stem_match"] * stem_sim
        if "dsp_flow" in norm_w and dsp_sim is not None:
            score += norm_w["dsp_flow"] * dsp_sim
        if "vibe_axis" in norm_w and vibe_sim is not None:
            score += norm_w["vibe_axis"] * vibe_sim

        tid = cand.get("track_id") or cand.get("id") or ""
        score -= float(skip_penalties.get(tid, 0.0))

        out.append({
            **cand,
            "score": float(score),
            "_weights_used": norm_w,
        })

    out.sort(key=lambda x: x["score"], reverse=True)
    return out
