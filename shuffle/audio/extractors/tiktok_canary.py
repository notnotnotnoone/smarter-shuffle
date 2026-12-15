"""TikTok Edit Canary: Deezer 'slowed + reverb' / 'sped up' knockoff detector + Last.fm tags.

Tracks the radioactive footprint TikTok edit audios leave across Deezer & Last.fm
without ever scraping TikTok.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from shuffle.audio.extractors.base import Extractor

log = logging.getLogger(__name__)

EDIT_CULTURE_TAGS = {
    "tiktok", "edit audio", "edit", "phonk", "brazilian phonk",
    "corecore", "sigma", "sped up", "slowed", "slowed and reverb",
    "nightcore", "velocity", "drift phonk",
}


def check_deezer_slowed_canary(title: str, artist: str = "", timeout: int = 8) -> dict[str, Any]:
    """Query Deezer for slowed / sped-up knockoffs of `title`."""
    if not (title or "").strip():
        return {"slowed_count": 0, "canary_score": 0.0}
    try:
        import requests

        base_title = title.strip().lower()
        found_ids: set[int] = set()
        for suffix in ("slowed", "sped up"):
            q = f"{title.strip()} {suffix}"
            r = requests.get(
                "https://api.deezer.com/search",
                params={"q": q, "limit": 10},
                timeout=timeout,
            )
            if r.status_code != 200:
                continue
            for item in (r.json() or {}).get("data") or []:
                t = (item.get("title") or "").lower()
                if base_title[:12] in t and any(
                    kw in t for kw in ("slowed", "reverb", "sped up", "speed up", "ultra slowed")
                ):
                    tid = item.get("id")
                    if tid is not None:
                        found_ids.add(tid)
        count = len(found_ids)
        # 3+ pitch-shifted knockoffs -> near-1.0 edit canary score.
        score = min(1.0, count / 4.0)
        return {"slowed_count": count, "canary_score": round(score, 3)}
    except Exception as exc:
        log.debug("Deezer slowed canary failed for %s: %s", title, exc)
        return {"slowed_count": 0, "canary_score": 0.0}


def fetch_lastfm_tags(title: str, artist: str, api_key: str | None = None, timeout: int = 8) -> list[str]:
    """Fetch top crowd tags from Last.fm if LASTFM_API_KEY is configured."""
    key = api_key or os.environ.get("LASTFM_API_KEY", "").strip()
    if not key or not title or not artist:
        return []
    try:
        import requests

        r = requests.get(
            "https://ws.audioscrobbler.com/2.0/",
            params={
                "method": "track.gettoptags",
                "artist": artist,
                "track": title,
                "api_key": key,
                "format": "json",
            },
            timeout=timeout,
        )
        if r.status_code != 200:
            return []
        tags = ((r.json() or {}).get("toptags") or {}).get("tag") or []
        return [str(t.get("name", "")).strip().lower() for t in tags[:15] if t.get("name")]
    except Exception as exc:
        log.debug("Last.fm tag lookup failed for %s - %s: %s", artist, title, exc)
        return []


class TikTokCanaryExtractor(Extractor):
    name = "tiktok_canary"

    def extract(
        self,
        audio_path: str | None,
        meta: dict[str, Any],
        ctx: dict[str, Any],
    ) -> dict[str, Any]:
        title = meta.get("title", "")
        artist = meta.get("artist", "")
        canary = check_deezer_slowed_canary(title, artist)
        tags = fetch_lastfm_tags(title, artist)
        edit_tags = [t for t in tags if t in EDIT_CULTURE_TAGS]
        tag_boost = min(0.5, 0.2 * len(edit_tags))
        combined = min(1.0, canary["canary_score"] + tag_boost)
        return {
            "slowed_count": canary["slowed_count"],
            "canary_score": round(combined, 3),
            "lastfm_tags": tags,
            "edit_tags": edit_tags,
        }
