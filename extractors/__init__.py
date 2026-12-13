"""Modular audio feature extractors controlled by config.yaml."""

from extractors.base import ExtractionPipeline, Extractor, blend_master_vector
from extractors.demucs import DemucsExtractor
from extractors.dsp import DspExtractor
from extractors.flamingo import MusicFlamingoExtractor
from extractors.mulan import MulanExtractor
from extractors.tiktok_canary import TikTokCanaryExtractor

__all__ = [
    "Extractor",
    "ExtractionPipeline",
    "blend_master_vector",
    "MulanExtractor",
    "MusicFlamingoExtractor",
    "DemucsExtractor",
    "DspExtractor",
    "TikTokCanaryExtractor",
]
