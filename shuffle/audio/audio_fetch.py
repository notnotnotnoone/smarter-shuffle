"""Datacenter-proof 30s audio preview fetcher: Deezer -> iTunes -> optional local yt-dlp.

Never runs yt-dlp on cloud/Modal runtimes (YouTube blocks datacenter IPs).
Never raises and never leaks tempfiles on failed downloads.
"""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile

log = logging.getLogger(__name__)


def _tmp(suffix: str) -> str:
    fd, p = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    return p


def fetch_deezer_preview(title: str, artist: str, timeout: int = 10) -> str | None:
    """Zero-auth Deezer 30s MP3 preview."""
    try:
        import requests

        q = f"{artist} {title}".strip()
        if not q:
            return None
        r = requests.get("https://api.deezer.com/search", params={"q": q}, timeout=timeout)
        if r.status_code != 200:
            return None
        data = (r.json() or {}).get("data") or []
        if not data:
            return None
        url = data[0].get("preview")
        if not url:
            return None
        dl = requests.get(url, timeout=timeout)
        if dl.status_code != 200 or not dl.content:
            return None
        p = _tmp(".mp3")
        with open(p, "wb") as f:
            f.write(dl.content)
        return p
    except Exception as exc:
        log.debug("Deezer preview failed for %s - %s: %s", artist, title, exc)
        return None


def fetch_itunes_preview(title: str, artist: str, timeout: int = 10) -> str | None:
    """Zero-auth iTunes Search API 30s M4A preview (datacenter-friendly fallback)."""
    try:
        import requests

        q = f"{artist} {title}".strip()
        if not q:
            return None
        r = requests.get(
            "https://itunes.apple.com/search",
            params={"term": q, "media": "music", "entity": "song", "limit": 3},
            timeout=timeout,
        )
        if r.status_code != 200:
            return None
        results = (r.json() or {}).get("results") or []
        url = next((item.get("previewUrl") for item in results if item.get("previewUrl")), None)
        if not url:
            return None
        dl = requests.get(url, timeout=timeout)
        if dl.status_code != 200 or not dl.content:
            return None
        p = _tmp(".m4a")
        with open(p, "wb") as f:
            f.write(dl.content)
        return p
    except Exception as exc:
        log.debug("iTunes preview failed for %s - %s: %s", artist, title, exc)
        return None


def fetch_ytdlp_local(yt_id: str, timeout: int = 25) -> str | None:
    """Optional local-only 30s rip via yt-dlp. Never call from cloud/Modal."""
    if not yt_id:
        return None
    out = _tmp(".opus")
    cmd = [
        "yt-dlp", "-f", "worstaudio",
        "--download-sections", "*00:00-00:30",
        "-x", "--audio-format", "opus", "--audio-quality", "32K",
        "-o", out,
        f"https://www.youtube.com/watch?v={yt_id}",
        "--force-keyframes-at-cuts",
    ]
    try:
        subprocess.run(cmd, timeout=timeout, check=True, capture_output=True)
        return out
    except Exception as exc:
        log.debug("yt-dlp local rip failed for %s: %s", yt_id, exc)
        try:
            os.remove(out)
        except Exception:
            pass
        return None


def fetch_preview(
    title: str,
    artist: str,
    *,
    yt_id: str | None = None,
    allow_ytdlp: bool = False,
) -> tuple[str | None, str | None]:
    """Run the datacenter-proof fallback chain: Deezer -> iTunes -> optional local yt-dlp.

    Returns (local_audio_path, source_name) or (None, None).
    """
    p = fetch_deezer_preview(title, artist)
    if p:
        return p, "deezer"
    p = fetch_itunes_preview(title, artist)
    if p:
        return p, "itunes"
    if allow_ytdlp and yt_id:
        p = fetch_ytdlp_local(yt_id)
        if p:
            return p, "ytdlp"
    return None, None
