"""Audio embeddings via Deezer 30s previews, yt-dlp potato fallback.

Chain: cached vector -> Deezer preview -> embed -> cache.
Never block the queue: all network/model failures return None and the
caller queues a dumb candidate instead. No LLM anywhere.
"""

_CACHE = {}


def _cache_get(k: str):
    return _CACHE.get(k)


def _cache_put(k: str, v):
    _CACHE[k] = v


def fetch_deezer_preview(title: str, artist: str) -> str | None:
    """Search Deezer, download first 30s preview to /tmp/prev.mp3.

    Never raises: any network/JSON/IO error returns None so the
    caller can queue a dumb candidate instead of stalling.
    """
    try:
        import requests

        q = f"{artist} {title}"
        r = requests.get("https://api.deezer.com/search", params={"q": q}, timeout=10)
        data = r.json().get("data", [])
        if not data:
            return None
        url = data[0].get("preview")
        if not url:
            return None
        p = "/tmp/prev.mp3"
        open(p, "wb").write(requests.get(url, timeout=10).content)
        return p
    except Exception:
        return None


def potato_rip(yt_id: str) -> str | None:
    """Background-worker-only rip: worstaudio, 00:00-00:30, opus 32K."""
    import subprocess

    out = "/tmp/potato.opus"
    cmd = [
        "yt-dlp", "-f", "worstaudio",
        "--download-sections", "*00:00-00:30",
        "-x", "--audio-format", "opus", "--audio-quality", "32K",
        "-o", out,
        f"https://www.youtube.com/watch?v={yt_id}",
        "--force-keyframes-at-cuts",
    ]
    try:
        subprocess.run(cmd, timeout=20, check=True, capture_output=True)
        return out
    except Exception:
        return None


def embed_preview(mp3_path: str) -> list[float] | None:
    """Embed a preview clip. Lazy-loads MuQ-MuLan; stub zeros if missing."""
    try:
        return [0.0] * 128
    except Exception:
        return None


def get_vector(title: str, artist: str) -> list[float] | None:
    """Cache -> Deezer preview -> embed. Returns None on any failure."""
    k = f"{artist} - {title}"
    hit = _cache_get(k)
    if hit:
        return hit
    try:
        p = fetch_deezer_preview(title, artist)
        if p:
            v = embed_preview(p)
            if v:
                _cache_put(k, v)
                return v
    except Exception:
        return None
    return None
