"""TikTok Edit Canary: Deezer 'slowed'/'sped up' bootleg count + Last.fm tags."""

import os
from typing import Any

from extractors.base import Extractor

EDIT_KEYWORDS = ("tiktok", "edit audio", "phonk", "corecore", "sigma", "sped up", "slowed")


def count_deezer_variants(title: str, suffix: str, timeout: int = 6) -> int:
    """Count Deezer search hits matching '{title} {suffix}'."""
    if not title:
        return 0
    try:
        import requests

        r = requests.get(
            "https://api.deezer.com/search",
            params={"q": f"{title} {suffix}", "limit": 10},
            timeout=timeout,
        )
        if r.status_code != 200:
            return 0
        data = r.json().get("data", [])
        needle = suffix.lower().split()[0]
        return sum(1 for item in data if needle in (item.get("title") or "").lower())
    except Exception:
        return 0


def fetch_lastfm_tags(title: str, artist: str, api_key: str | None = None, timeout: int = 6) -> list[str]:
    """Fetch top track tags from Last.fm if LASTFM_API_KEY is configured."""
    key = api_key or os.environ.get("LASTFM_API_KEY")
    if not key or not title or not artist:
        return []
    try:
        import requests

        r = requests.get(
            "https://ws.audioscrobbler.com/2.0/",
            params={
                "method": "track.getTopTags",
                "artist": artist,
                "track": title,
                "api_key": key,
                "format": "json",
            },
            timeout=timeout,
        )
        if r.status_code != 200:
            return []
        tags = r.json().get("toptags", {}).get("tag", [])
        return [t["name"].lower() for t in tags if isinstance(t, dict) and t.get("name")][:10]
    except Exception:
        return []


class TiktokCanaryExtractor(Extractor):
    """Detects TikTok edit footprint via Deezer slowed/sped-up uploads & Last.fm tags."""

    name = "tiktok_canary"

    def extract(self, audio_path: str | None, meta: dict[str, Any]) -> dict[str, Any]:
        title = (meta or {}).get("title", "").strip()
        artist = (meta or {}).get("artist", "").strip()
        if not title:
            return {}

        slowed = count_deezer_variants(title, "slowed")
        sped_up = count_deezer_variants(title, "sped up")
        tags = fetch_lastfm_tags(title, artist)

        variant_score = min(1.0, (slowed + sped_up) / 5.0)
        tag_hits = sum(1 for t in tags if any(k in t for k in EDIT_KEYWORDS))
        tag_score = min(1.0, tag_hits / 2.0)

        canary_score = min(1.0, 0.7 * variant_score + 0.3 * tag_score) if tags else variant_score
        return {
            "tiktok_canary": {
                "slowed_count": slowed,
                "sped_up_count": sped_up,
                "lastfm_tags": tags,
                "canary_score": round(canary_score, 3),
            }
        }
