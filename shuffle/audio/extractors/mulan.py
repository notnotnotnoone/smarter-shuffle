"""Core joint audio + text embedder: MuQ-MuLan -> LAION-CLAP -> deterministic stub.

Maps raw audio clips and English vibe/critic text into the exact same vector space.
"""

from __future__ import annotations

import hashlib
import logging
import os
import random as _r
from typing import Any

from shuffle.audio.device_loader import detect_device
from shuffle.audio.extractors.base import Extractor

log = logging.getLogger(__name__)


class MulanExtractor(Extractor):
    name = "mulan"

    def __init__(self, max_cpu_threads: int = 4):
        self.max_cpu_threads = max_cpu_threads
        self._backend: str | None = None
        self._model: Any = None
        self._processor: Any = None
        self._device_spec = None

    def _ensure_loaded(self) -> str:
        if self._backend is not None:
            return self._backend

        self._device_spec = detect_device(prefer_4bit=False, max_cpu_threads=self.max_cpu_threads)

        # 1. Preferred: OpenMuQ/MuQ-MuLan-large (joint music + text)
        try:
            import torch  # type: ignore
            from muq import MuQMuLan  # type: ignore

            model = MuQMuLan.from_pretrained("OpenMuQ/MuQ-MuLan-large")
            model = model.to(self._device_spec.device).eval()
            self._model = model
            self._backend = "muq_mulan"
            log.info("Loaded MuQ-MuLan on %s", self._device_spec.device)
            return self._backend
        except Exception as exc:
            log.debug("MuQ-MuLan unavailable (%s), trying LAION-CLAP", exc)

        # 2. Fallback: LAION-CLAP (native transformers, joint audio + text)
        try:
            import torch  # type: ignore
            from transformers import ClapModel, ClapProcessor  # type: ignore

            model = ClapModel.from_pretrained("laion/clap-htsat-unfused")
            proc = ClapProcessor.from_pretrained("laion/clap-htsat-unfused")
            model = model.to(self._device_spec.device).eval()
            self._model = model
            self._processor = proc
            self._backend = "clap"
            log.info("Loaded LAION-CLAP on %s", self._device_spec.device)
            return self._backend
        except Exception as exc:
            log.debug("LAION-CLAP unavailable (%s), using deterministic stub", exc)

        self._backend = "stub"
        return self._backend

    def embed_audio(self, audio_path: str) -> list[float] | None:
        if not audio_path or not os.path.isfile(audio_path):
            return None

        # Decode first so invalid/stub test files never trigger a giant model download.
        try:
            import librosa  # type: ignore
            y_24k, _ = librosa.load(audio_path, sr=24000, mono=True, duration=30)
            audio_decoded = True
        except Exception:
            y_24k = None
            audio_decoded = False

        if audio_decoded:
            backend = self._ensure_loaded()
            try:
                import torch  # type: ignore

                if backend == "muq_mulan":
                    wav = torch.tensor(y_24k, dtype=torch.float32).unsqueeze(0).to(self._device_spec.device)
                    with torch.no_grad():
                        emb = self._model(wavs=wav)
                    return emb[0].detach().cpu().float().tolist()

                if backend == "clap":
                    import librosa  # type: ignore
                    y_48k, _ = librosa.load(audio_path, sr=48000, mono=True, duration=30)
                    inp = self._processor(audio=y_48k, return_tensors="pt", sampling_rate=48000)
                    inp = {k: v.to(self._device_spec.device) for k, v in inp.items()}
                    with torch.no_grad():
                        emb = self._model.get_audio_features(**inp)
                    emb = getattr(emb, "pooler_output", emb)  # transformers 5 wraps it
                    return emb[0].detach().cpu().float().tolist()
            except Exception as exc:
                log.warning("Audio embedding failed on %s: %s", backend, exc)

        # Deterministic per-file 128-d fallback stub.
        try:
            with open(audio_path, "rb") as f:
                h = hashlib.md5(f.read(65536)).hexdigest()
            rng = _r.Random(h)
            return [rng.uniform(-1, 1) for _ in range(128)]
        except Exception:
            return None

    def embed_text(self, text: str) -> list[float] | None:
        text = (text or "").strip()
        if not text:
            return None
        backend = self._ensure_loaded()
        try:
            import torch  # type: ignore

            if backend == "muq_mulan":
                with torch.no_grad():
                    emb = self._model(texts=[text])
                return emb[0].detach().cpu().float().tolist()

            if backend == "clap":
                inp = self._processor(text=[text], return_tensors="pt", padding=True)
                inp = {k: v.to(self._device_spec.device) for k, v in inp.items()}
                with torch.no_grad():
                    emb = self._model.get_text_features(**inp)
                emb = getattr(emb, "pooler_output", emb)
                return emb[0].detach().cpu().float().tolist()
        except Exception as exc:
            log.debug("Text embedding failed on %s: %s", backend, exc)

        h = hashlib.md5(text.encode("utf-8")).hexdigest()
        rng = _r.Random(h)
        return [rng.uniform(-1, 1) for _ in range(128)]

    def extract(
        self,
        audio_path: str | None,
        meta: dict[str, Any],
        ctx: dict[str, Any],
    ) -> dict[str, Any]:
        vec = self.embed_audio(audio_path) if audio_path else None
        return {
            "audio_vec": vec,
            "backend": self._backend or "stub",
            "dim": len(vec) if vec else 0,
        }
