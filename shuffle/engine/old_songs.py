"""Songs you already have, worth hearing again: half-forgotten ones that fit now."""

import logging
import random

from shuffle.engine import brain

log = logging.getLogger(__name__)

DAY = 86400
REST_DAYS = 3
NEVER_PLAYED_DAYS = 60


def choose_old(library: list[dict], last_played: dict[str, float], session_ids: set[str],
               now: float, n: int = 8, sample: int = 24, vec_fn=None,
               taste_vec: list[float] | None = None, rng=random.Random()) -> list[dict]:
    ranked = []
    for song in library or []:
        tid = song.get("id")
        if not tid or tid in session_ids:
            continue
        heard = last_played.get(tid)
        days = NEVER_PLAYED_DAYS if heard is None else (now - heard) / DAY
        if heard is not None and days < REST_DAYS:
            continue
        weight = min(days, NEVER_PLAYED_DAYS) + 1
        via = "never played here" if heard is None else f"last heard {int(days)} days ago"
        # Weighted draw without replacement: biggest keys win.
        ranked.append((rng.random() ** (1.0 / weight), {**song, "band": "old", "via": via}))
    picks = [song for _, song in sorted(ranked, key=lambda r: r[0], reverse=True)[:sample]]

    if vec_fn and taste_vec:
        def fit(song):
            try:
                return brain.cosine(vec_fn(song["title"], song["artist"]), taste_vec)
            except Exception as exc:
                log.debug("no vector for %s: %s", song.get("title"), exc)
                return 0.0

        picks.sort(key=fit, reverse=True)
    return picks[:n]
