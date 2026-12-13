"""HTDemucs 4-stem separator + per-stem MuQ-MuLan embedding extractor."""

import os
import tempfile
from typing import Any

from extractors.base import Extractor
from extractors.mulan import MulanExtractor
import device_loader

_DEMUCS_MODEL = None
STEM_NAMES = ("drums", "bass", "other", "vocals")


def _load_demucs():
    global _DEMUCS_MODEL
    if _DEMUCS_MODEL is not None:
        return _DEMUCS_MODEL
    from demucs.pretrained import get_model  # type: ignore

    device = device_loader.detect_device()
    model = get_model("htdemucs").to(device).eval()
    _DEMUCS_MODEL = (model, device)
    return _DEMUCS_MODEL


class DemucsExtractor(Extractor):
    """Splits audio into vocals/drums/bass/other stems and embeds each with MuLan."""

    name = "demucs"

    def __init__(self, mulan: MulanExtractor | None = None):
        self.mulan = mulan or MulanExtractor()

    def extract(self, audio_path: str | None, meta: dict[str, Any]) -> dict[str, Any]:
        if not audio_path:
            return {}
        try:
            import torch  # type: ignore
            import torchaudio  # type: ignore
            from demucs.apply import apply_model  # type: ignore

            model, device = _load_demucs()
            wav, sr = torchaudio.load(audio_path)
            if wav.shape[0] == 1:
                wav = wav.repeat(2, 1)
            wav = wav.unsqueeze(0).to(device)
            with torch.no_grad():
                sources = apply_model(model, wav, split=True, overlap=0.25)[0]

            stem_vecs: dict[str, list[float]] = {}
            with tempfile.TemporaryDirectory() as tmpdir:
                for idx, stem_name in enumerate(model.sources):
                    stem_path = os.path.join(tmpdir, f"{stem_name}.wav")
                    torchaudio.save(stem_path, sources[idx].cpu(), sr)
                    stem_vecs[stem_name] = self.mulan.embed_audio(
                        stem_path, cache_key=f"{meta.get('title', '')}:{stem_name}"
                    )
            return {"stem_vecs": stem_vecs}
        except Exception:
            return {}
