"""Explainability: zero-LLM receipts + playlist description hack + galaxy dump.

Global constraints: no LLM anywhere in v0.1; playlist description
max 300 chars, updated at most once per minute (rate-limiting is the
caller's job); galaxy.json is the only brain <-> galaxy contract.
"""


def make_reason(track: dict, top_pos: dict, yt_source: dict, wildcard: bool, score: float) -> dict:
    return {
        "track": track.get("title"),
        "top_pos": top_pos.get("title"),
        "yt_source": yt_source.get("title"),
        "wildcard": wildcard,
        "score": round(score, 3),
    }


def to_playlist_desc(reason: dict) -> str:
    w = " wildcard YOLO." if reason["wildcard"] else "."
    s = f"Last: {reason['track']} \u2014 replayed {reason['top_pos']} pushed me ({reason['score']}). YT after {reason['yt_source']}{w}"
    return s[:300]


def dump_galaxy(tracks: list[dict], path: str = "galaxy.json"):
    import json

    with open(path, "w", encoding="utf-8") as f:
        json.dump(tracks, f)
