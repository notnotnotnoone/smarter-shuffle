"""Modular audio feature extractors controlled by config.yaml."""

from shuffle.audio.extractors.base import ExtractionPipeline, Extractor, blend_master_vector
from shuffle.audio.extractors.demucs import DemucsExtractor
from shuffle.audio.extractors.dsp import DspExtractor
from shuffle.audio.extractors.flamingo import MusicFlamingoExtractor
from shuffle.audio.extractors.mulan import MulanExtractor
from shuffle.audio.extractors.tiktok_canary import TikTokCanaryExtractor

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
