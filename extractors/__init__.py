"""Modular audio and metadata extractors."""

from extractors.base import Extractor, run_extractors
from extractors.mulan import MulanExtractor
from extractors.flamingo import FlamingoExtractor
from extractors.demucs import DemucsExtractor
from extractors.dsp import DspExtractor
from extractors.tiktok_canary import TiktokCanaryExtractor


def build_extractors(pipeline_cfg) -> list[Extractor]:
    """Instantiate enabled extractors in pipeline execution order."""
    extractors: list[Extractor] = []
    mulan = MulanExtractor() if getattr(pipeline_cfg, "mulan", True) else None
    if mulan is not None:
        extractors.append(mulan)
    if getattr(pipeline_cfg, "flamingo", False):
        extractors.append(FlamingoExtractor())
    if getattr(pipeline_cfg, "demucs", False):
        extractors.append(DemucsExtractor(mulan=mulan))
    if getattr(pipeline_cfg, "dsp", True):
        extractors.append(DspExtractor())
    if getattr(pipeline_cfg, "tiktok_canary", True):
        extractors.append(TiktokCanaryExtractor())
    return extractors


__all__ = [
    "Extractor",
    "run_extractors",
    "build_extractors",
    "MulanExtractor",
    "FlamingoExtractor",
    "DemucsExtractor",
    "DspExtractor",
    "TiktokCanaryExtractor",
]
