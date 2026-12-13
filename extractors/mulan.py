"""MuQ-MuLan (with CLAP & deterministic stub fallback) audio + text embedder."""

import hashlib
import math
import random
from typing import Any

from extractors.base import Extractor
import device_loader

_MULAN_MODEL = None
_CLAP_MODEL = None


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [float(x / norm) for x in vec]


def _stub_vector(key: str, dim: int = 512) -> list[float]:
    h = hashlib.md5(key.encode("utf-8", errors="ignore")).hexdigest()
    rng = random.Random(h)
    return _l2_normalize([rng.uniform(-1.0, 1.0) for _ in range(dim)])


def _load_mulan():
    global _MULAN_MODEL
    if _MULAN_MODEL is not None:
        return _MULAN_MODEL
    from muq import MuQMuLan  # type: ignore

    device = device_loader.detect_device()
    if device == "cpu":
        device_loader.configure_cpu_threads()
    model = MuQMuLan.from_pretrained("OpenMuQ/MuQ-MuLan-large")
    model = model.to(device).eval()
    _MULAN_MODEL = (model, device)
    return _MULAN_MODEL


def _load_clap():
    global _CLAP_MODEL
    if _CLAP_MODEL is not None:
        return _CLAP_MODEL
    from transformers import ClapModel, ClapProcessor  # type: ignore

    device = device_loader.detect_device()
    if device == "cpu":
        device_loader.configure_cpu_threads()
    model = ClapModel.from_pretrained("laion/clap-htsat-unfused").to(device).eval()
    proc = ClapProcessor.from_pretrained("laion/clap-htsat-unfused")
    _CLAP_MODEL = (model, proc, device)
    return _CLAP_MODEL


class MulanExtractor(Extractor):
    """Joint audio-text embedder using MuQ-MuLan -> LAION-CLAP -> deterministic stub."""

    name = "mulan"

    def embed_audio(self, audio_path: str, cache_key: str = "") -> list[float]:
        # 1. Try MuQ-MuLan
        try:
            import torch  # type: ignore
            import librosa  # type: ignore

            model, device = _load_mulan()
            wav, _ = librosa.load(audio_path, sr=24000, mono=True, duration=30)
            wav_t = torch.tensor(wav, dtype=torch.float32).unsqueeze(0).to(device)
            with torch.no_grad():
                emb = model(wavs=wav_t)[0].detach().cpu().tolist()
            return _l2_normalize(emb)
        except Exception:
            pass

        # 2. Try LAION-CLAP
        try:
            import torch  # type: ignore
            import librosa  # type: ignore

            model, proc, device = _load_clap()
            wav, _ = librosa.load(audio_path, sr=48000, mono=True, duration=30)
            inp = proc(audios=wav, return_tensors="pt", sampling_rate=48000).to(device)
            with torch.no_grad():
                emb = model.get_audio_features(**inp)[0].detach().cpu().tolist()
            return _l2_normalize(emb)
        except Exception:
            pass

        # 3. Deterministic stub fallback
        try:
            with open(audio_path, "rb") as f:
                data = f.read(65536)
            h = hashlib.md5(data).hexdigest()
            rng = random.Random(h)
            return _l2_normalize([rng.uniform(-1.0, 1.0) for _ in range(512)])
        except Exception:
            return _stub_vector(cache_key or audio_path, dim=512)

    def embed_text(self, text: str) -> list[float]:
        if not text:
            return []
        try:
            import torch  # type: ignore

            model, _device = _load_mulan()
            with torch.no_grad():
                emb = model(texts=[text])[0].detach().cpu().tolist()
            return _l2_normalize(emb)
        except Exception:
            pass

        try:
            import torch  # type: ignore

            model, proc, device = _load_clap()
            inp = proc(text=[text], return_tensors="pt", padding=True).to(device)
            with torch.no_grad():
                emb = model.get_text_features(**inp)[0].detach().cpu().tolist()
            return _l2_normalize(emb)
        except Exception:
            pass

        return _stub_vector(f"text:{text}", dim=512)

    def extract(self, audio_path: str | None, meta: dict[str, Any]) -> dict[str, Any]:
        if not audio_path:
            return {}
        key = f"{meta.get('artist', '')} - {meta.get('title', '')}"
        vec = self.embed_audio(audio_path, cache_key=key)
        return {"audio_vec": vec}
