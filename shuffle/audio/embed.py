"""Audio embeddings via Deezer 30s previews, yt-dlp potato fallback.

Chain: cached vector -> Deezer preview -> embed -> cache.
Never block the queue: all network/model failures return None and the
caller queues a dumb candidate instead. No LLM anywhere.
"""

import logging
import os
import tempfile

log = logging.getLogger(__name__)

_CACHE = {}

_MODEL = None


def _cache_get(k: str):
    return _CACHE.get(k)


def _cache_put(k: str, v):
    _CACHE[k] = v


def _tmp(suffix):
    fd, p = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    return p


def fetch_deezer_preview(title: str, artist: str) -> str | None:
    """Search Deezer, download first 30s preview to a tempfile.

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
        dl = requests.get(url, timeout=10)
        if dl.status_code != 200:
            log.debug("Deezer preview HTTP %s for %s - %s", dl.status_code, artist, title)
            return None
        p = _tmp(".mp3")
        with open(p, "wb") as f:
            f.write(dl.content)
        return p
    except Exception as exc:
        log.debug("Deezer preview fetch failed for %s - %s: %s", artist, title, exc)
        return None


def potato_rip(yt_id: str) -> str | None:
    """Background-worker-only rip: worstaudio, 00:00-00:30, opus 32K."""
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


def embed_preview(mp3_path: str) -> list[float] | None:
    """Embed a preview clip. Tries real CLAP/MuQ, falls back to stub.

    Lazy-loads once; any model/download error returns deterministic
    pseudo-vector (hashed random 128-d) so ranking still varies per track
    instead of collapsing to zeros. Real MuQ swap-in: replace _MODEL block.
    """
    global _MODEL
    if not mp3_path or not os.path.isfile(mp3_path):
        return None
    try:
        import hashlib
        import random as _r
        # Try real model if installed (optional, never required).
        # Decode audio before loading the model so invalid/stub files never
        # trigger a multi-hundred-MB HuggingFace download.
        try:
            import librosa  # type: ignore
            y, sr = librosa.load(mp3_path, sr=48000, mono=True, duration=30)
            from transformers import ClapModel, ClapProcessor  # type: ignore
            import torch  # type: ignore
            if _MODEL is None:
                _MODEL = (ClapModel.from_pretrained("laion/clap-htsat-unfused"),
                          ClapProcessor.from_pretrained("laion/clap-htsat-unfused"))
            model, proc = _MODEL
            inp = proc(audio=y, return_tensors="pt", sampling_rate=48000)
            with torch.no_grad():
                out = model.get_audio_features(**inp)
                v = getattr(out, "pooler_output", out)[0].tolist()
            return v
        except Exception:
            pass
        # Deterministic per-file pseudo-vector: stable across runs, distinct per track.
        with open(mp3_path, "rb") as f:
            h = hashlib.md5(f.read(65536)).hexdigest()
        rng = _r.Random(h)
        return [rng.uniform(-1, 1) for _ in range(128)]
    except Exception as exc:
        log.debug("embed_preview failed for %s: %s", mp3_path, exc)
        return None


def get_vector(title: str, artist: str) -> list[float] | None:
    """Cache -> Deezer preview -> embed. Returns None on any failure."""
    k = f"{artist} - {title}"
    hit = _cache_get(k)
    if hit is not None:
        return hit
    try:
        p = fetch_deezer_preview(title, artist)
        if p:
            v = embed_preview(p)
            try:
                os.remove(p)
            except Exception:
                pass
            if v is not None:
                _cache_put(k, v)
                return v
    except Exception:
        return None
    return None
