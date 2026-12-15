"""HTDemucs 4-stem separator (vocals, drums, bass, other) + per-stem embedding.

Optional GPU flex: separates the 30-second clip into 4 stems and embeds each
stem through the active MulanExtractor so the reranker can match by drum pocket,
bassline, or vocal texture independently.
"""

from __future__ import annotations

import logging
import os
import tempfile
from typing import Any

from shuffle.audio.device_loader import detect_device
from shuffle.audio.extractors.base import Extractor

log = logging.getLogger(__name__)

STEM_NAMES = ("drums", "bass", "other", "vocals")


class DemucsExtractor(Extractor):
    name = "demucs"

    def __init__(self, embedder=None, max_cpu_threads: int = 4, model_name: str = "htdemucs"):
        self.embedder = embedder
        self.max_cpu_threads = max_cpu_threads
        self.model_name = model_name
        self._model: Any = None
        self._device: str = "cpu"
        self._unavailable = False

    def _ensure_loaded(self) -> bool:
        if self._model is not None:
            return True
        if self._unavailable:
            return False
        spec = detect_device(prefer_4bit=False, max_cpu_threads=self.max_cpu_threads)
        self._device = spec.device
        if spec.device == "cpu":
            log.warning(
                "HTDemucs is running on CPU — this will be slow. "
                "Disable pipeline.demucs in config.yaml or run with runtime: modal."
            )
        try:
            from demucs.pretrained import get_model  # type: ignore

            model = get_model(self.model_name)
            model.to(self._device)
            model.eval()
            self._model = model
            log.info("Loaded %s on %s", self.model_name, self._device)
            return True
        except Exception as exc:
            log.warning("HTDemucs unavailable (%s); skipping stem split", exc)
            self._unavailable = True
            return False

    def extract(
        self,
        audio_path: str | None,
        meta: dict[str, Any],
        ctx: dict[str, Any],
    ) -> dict[str, Any]:
        if not audio_path or not os.path.isfile(audio_path) or self.embedder is None:
            return {}
        if not self._ensure_loaded():
            return {}
        try:
            import librosa  # type: ignore
            import soundfile as sf  # type: ignore
            import torch  # type: ignore
            from demucs.apply import apply_model  # type: ignore

            sr = getattr(self._model, "samplerate", 44100)
            y, _ = librosa.load(audio_path, sr=sr, mono=False, duration=30)
            if y.ndim == 1:
                y = y[None, :].repeat(2, axis=0)
            elif y.shape[0] == 1:
                y = y.repeat(2, axis=0)
            elif y.shape[0] > 2:
                y = y[:2]

            wav = torch.tensor(y, dtype=torch.float32).unsqueeze(0).to(self._device)
            with torch.no_grad():
                sources = apply_model(self._model, wav, split=True, overlap=0.25)[0]

            source_names = getattr(self._model, "sources", STEM_NAMES)
            stems: dict[str, list[float]] = {}
            with tempfile.TemporaryDirectory() as tmpdir:
                for idx, name in enumerate(source_names):
                    stem_path = os.path.join(tmpdir, f"{name}.wav")
                    audio_np = sources[idx].detach().cpu().numpy().T
                    sf.write(stem_path, audio_np, sr)
                    vec = self.embedder.embed_audio(stem_path)
                    if vec is not None:
                        stems[str(name)] = vec
            return {"stems": stems} if stems else {}
        except Exception as exc:
            log.warning("HTDemucs stem extraction failed: %s", exc)
            return {}
