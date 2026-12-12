"""Brain: session magnet + fused ranking with OG anchor and chaos pick.

Global constraints: never block the queue; no LLM. This module is pure
math over vectors from embed.get_vector — cosine similarity, weighted
fuse of session/long-term/OG vectors, and an epsilon-greedy chaos pick.
"""

import math
import random


def cosine(a, b):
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
