"""Which kind of song comes next: old or new, and how far from what's playing."""

import random

BANDS = ("near", "mid", "far")

# Far jumps change genre, so a smooth tempo/key hand-off matters more than taste.
FAR_WEIGHTS = {"galaxy_proximity": 0.15, "stem_match": 0.20, "dsp_flow": 0.45,
               "vibe_axis": 0.10, "yt_rank": 0.0, "novelty": 0.10}


def band_odds(reach: float) -> dict[str, float]:
    return {"near": 1.0 - reach, "mid": 0.65 * reach, "far": 0.35 * reach}


def roll_side(blend: float, have_old: bool, have_new: bool, rng=random.random) -> str:
    if not have_old and not have_new:
        return ""
    if not have_old:
        return "new"
    if not have_new:
        return "old"
    return "old" if rng() < blend else "new"


def roll_band(reach: float, available: set[str], rng=random.random) -> str | None:
    if not available:
        return None
    roll, total, rolled = rng(), 0.0, BANDS[-1]
    for band, odds in band_odds(reach).items():
        total += odds
        if roll < total:
            rolled = band
            break
    at = BANDS.index(rolled)
    # Step nearer first, then farther.
    for band in (*reversed(BANDS[: at + 1]), *BANDS[at + 1:]):
        if band in available:
            return band
    return None
