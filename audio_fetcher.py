"""Datacenter-proof 30s audio preview fetcher: Deezer -> iTunes -> optional local yt-dlp."""

import os
import tempfile


def _tmp(suffix: str) -> str:
    fd, p = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    return p


def fetch_deezer_preview(title: str, artist: str, timeout: int = 10) -> str | None:
    """Search Deezer, download 30s MP3 preview to a tempfile. Never raises."""
    try:
        import requests

        q = f"{artist} {title}".strip()
        if not q:
            return None
        r = requests.get("https://api.deezer.com/search", params={"q": q}, timeout=timeout)
        if r.status_code != 200:
            return None
        data = r.json().get("data", [])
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
    except Exception:
        return None


def fetch_itunes_preview(title: str, artist: str, timeout: int = 10) -> str | None:
    """Search iTunes Search API, download 30s M4A preview to a tempfile. Never raises."""
    try:
        import requests

        term = f"{artist} {title}".strip()
        if not term:
            return None
        r = requests.get(
            "https://itunes.apple.com/search",
            params={"term": term, "media": "music", "entity": "song", "limit": 1},
            timeout=timeout,
        )
        if r.status_code != 200:
            return None
        results = r.json().get("results", [])
        if not results:
            return None
        url = results[0].get("previewUrl")
        if not url:
            return None
        dl = requests.get(url, timeout=timeout)
        if dl.status_code != 200 or not dl.content:
            return None
        p = _tmp(".m4a")
        with open(p, "wb") as f:
            f.write(dl.content)
        return p
    except Exception:
        return None


def fetch_yt_dlp_preview(yt_id: str) -> str | None:
    """Local-only fallback: worstaudio, 00:00-00:30, opus 32K."""
    if not yt_id:
        return None
    import subprocess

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
        subprocess.run(cmd, timeout=25, check=True, capture_output=True)
        return out
    except Exception:
        try:
            os.remove(out)
        except Exception:
            pass
        return None


def fetch_preview(
    title: str,
    artist: str,
    yt_id: str | None = None,
    allow_yt_dlp: bool = False,
) -> tuple[str | None, str | None]:
    """Fetch 30s preview via Deezer -> iTunes -> optional local yt-dlp.

    Returns (filepath, source_name) or (None, None).
    """
    p = fetch_deezer_preview(title, artist)
    if p:
        return p, "deezer"

    p = fetch_itunes_preview(title, artist)
    if p:
        return p, "itunes"

    if allow_yt_dlp and yt_id:
        p = fetch_yt_dlp_preview(yt_id)
        if p:
            return p, "yt_dlp"

    return None, None
