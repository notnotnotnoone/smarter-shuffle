"""Abstract Extractor interface and config-driven ExtractionPipeline.

Every extractor takes (audio_path, meta, ctx) and returns a dict (never raises).
When both MuQ-MuLan audio and Music Flamingo critic summary are available, the
Master Vector blends 75% audio + 25% critic text (embedded in the same vector
space via MuQ-MuLan's text encoder) and L2-normalizes the result.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import logging
import math
from typing import Any

from shuffle.config import AppConfig, load_config

log = logging.getLogger(__name__)


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return list(vec)
    return [x / norm for x in vec]


def blend_master_vector(
    audio_vec: list[float] | None,
    text_vec: list[float] | None,
    audio_weight: float = 0.75,
) -> list[float] | None:
    """Blend 75% audio + 25% critic-text into one normalized Master Vector."""
    if audio_vec is None:
        return _l2_normalize(text_vec) if text_vec is not None else None
    if text_vec is None or len(text_vec) != len(audio_vec):
        return _l2_normalize(audio_vec)
    a = _l2_normalize(audio_vec)
    t = _l2_normalize(text_vec)
    tw = 1.0 - audio_weight
    blended = [audio_weight * x + tw * y for x, y in zip(a, t)]
    return _l2_normalize(blended)


class Extractor(ABC):
    name: str = "base"

    @abstractmethod
    def extract(
        self,
        audio_path: str | None,
        meta: dict[str, Any],
        ctx: dict[str, Any],
    ) -> dict[str, Any]:
        """Extract features from a 30s audio clip and/or track metadata."""


class ExtractionPipeline:
    """Runs only the extractors toggled on in config.yaml."""

    def __init__(self, cfg: AppConfig | None = None, extractors: list[Extractor] | None = None):
        self.cfg = cfg or load_config()
        if extractors is not None:
            self.extractors = list(extractors)
        else:
            self.extractors = self._build_default_extractors()

    def _build_default_extractors(self) -> list[Extractor]:
        from shuffle.audio.extractors.demucs import DemucsExtractor
        from shuffle.audio.extractors.dsp import DspExtractor
        from shuffle.audio.extractors.flamingo import MusicFlamingoExtractor
        from shuffle.audio.extractors.mulan import MulanExtractor
        from shuffle.audio.extractors.tiktok_canary import TikTokCanaryExtractor

        p = self.cfg.pipeline
        out: list[Extractor] = []
        # Run canary before Flamingo so Last.fm/canary metadata can be passed into Flamingo's prompt.
        if p.tiktok_canary:
            out.append(TikTokCanaryExtractor())
        if p.dsp:
            out.append(DspExtractor())
        mulan_ext = MulanExtractor(max_cpu_threads=self.cfg.modal.cpu_cores) if p.mulan else None
        if mulan_ext is not None:
            out.append(mulan_ext)
        if p.flamingo:
            out.append(MusicFlamingoExtractor(max_cpu_threads=self.cfg.modal.cpu_cores))
        if p.demucs:
            out.append(DemucsExtractor(embedder=mulan_ext, max_cpu_threads=self.cfg.modal.cpu_cores))
        return out

    def get_mulan(self):
        for ext in self.extractors:
            if ext.name == "mulan":
                return ext
        return None

    def run(self, audio_path: str | None, meta: dict[str, Any]) -> dict[str, Any]:
        """Execute all enabled extractors and assemble the unified TrackFeatures dict."""
        ctx: dict[str, Any] = {}
        for ext in self.extractors:
            try:
                res = ext.extract(audio_path, meta, ctx)
                if isinstance(res, dict):
                    ctx[ext.name] = res
            except Exception as exc:
                log.warning("Extractor %s failed: %s", ext.name, exc)

        audio_vec = (ctx.get("mulan") or {}).get("audio_vec")
        critic = ctx.get("flamingo") or None
        text_vec = None

        # Embed Music Flamingo's vibe summary in the same MuQ-MuLan vector space (zero extra model).
        if critic and isinstance(critic, dict):
            summary = critic.get("vibe_summary") or ""
            mulan_ext = self.get_mulan()
            if summary and mulan_ext is not None and hasattr(mulan_ext, "embed_text"):
                try:
                    text_vec = mulan_ext.embed_text(summary)
                except Exception as exc:
                    log.debug("Failed to embed critic summary: %s", exc)

        master_vec = blend_master_vector(audio_vec, text_vec, audio_weight=0.75)

        return {
            "master_vec": master_vec,
            "audio_vec": audio_vec,
            "text_vec": text_vec,
            "stems": (ctx.get("demucs") or {}).get("stems"),
            "dsp": ctx.get("dsp"),
            "critic": critic,
            "canary": ctx.get("tiktok_canary"),
        }
