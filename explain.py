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


def make_pool_reason(entry: dict, score: float, dsp_flow: float | None) -> dict:
    return {
        "track": entry.get("title"),
        "artist": entry.get("artist"),
        "side": entry.get("side"),
        "band": entry.get("band"),
        "via": entry.get("via"),
        "score": round(score, 3),
        "dsp_flow": None if dsp_flow is None else round(dsp_flow, 3),
        "wildcard": entry.get("band") == "far",
    }


def _pool_desc(r: dict) -> str:
    song = f"{r['track']} by {r['artist']}"
    if r["band"] == "far":
        flow = r.get("dsp_flow")
        bpm = "" if flow is None else f", BPM match {flow:.1f}"
        return f"Far jump via {r['via']} \u2014 {song}{bpm}."
    if r["side"] == "old":
        return f"Old favorite: {song} \u2014 {r['via']}."
    return f"New: {song} ({r['via']})."


def to_playlist_desc(reason: dict) -> str:
    if "band" in reason:
        return _pool_desc(reason)[:300]
    w = " wildcard YOLO." if reason["wildcard"] else "."
    s = f"Last: {reason['track']} \u2014 replayed {reason['top_pos']} pushed me ({reason['score']}). YT after {reason['yt_source']}{w}"
    return s[:300]


def dump_galaxy(tracks: list[dict], path: str = "galaxy.json"):
    import json

    with open(path, "w", encoding="utf-8") as f:
        json.dump(tracks, f)
