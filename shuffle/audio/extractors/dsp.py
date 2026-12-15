"""Zero-VRAM CPU DSP extractor (librosa): BPM, musical key, and loudness (dB).

Prevents musical whiplash in the queue (e.g. jumping from 88 BPM to 145 BPM)
for ~0.2s of CPU time and 0 MB GPU VRAM.
"""

from __future__ import annotations

import logging
import math
import os
from typing import Any

from shuffle.audio.extractors.base import Extractor

log = logging.getLogger(__name__)

PITCH_CLASSES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# Krumhansl-Schmuckler key profiles
_MAJOR_PROFILE = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
_MINOR_PROFILE = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def estimate_key_from_chroma(chroma_mean: list[float]) -> str:
    """Match a 12-bin chroma mean vector to the best Major/Minor key."""
    if not chroma_mean or len(chroma_mean) != 12:
        return "unknown"
    best_key = "C major"
    best_score = -1e9
    for shift in range(12):
        rot = chroma_mean[shift:] + chroma_mean[:shift]
        maj = sum(a * b for a, b in zip(rot, _MAJOR_PROFILE))
        if maj > best_score:
            best_score = maj
            best_key = f"{PITCH_CLASSES[shift]} major"
        mn = sum(a * b for a, b in zip(rot, _MINOR_PROFILE))
        if mn > best_score:
            best_score = mn
            best_key = f"{PITCH_CLASSES[shift]} minor"
    return best_key


class DspExtractor(Extractor):
    name = "dsp"

    def extract(
        self,
        audio_path: str | None,
        meta: dict[str, Any],
        ctx: dict[str, Any],
    ) -> dict[str, Any]:
        if not audio_path or not os.path.isfile(audio_path):
            return {}
        try:
            import librosa  # type: ignore
            import numpy as np

            y, sr = librosa.load(audio_path, sr=22050, mono=True, duration=30)
            if y is None or len(y) == 0:
                return {}

            tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
            bpm = float(np.atleast_1d(tempo)[0])

            chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
            chroma_mean = chroma.mean(axis=1).tolist()
            musical_key = estimate_key_from_chroma(chroma_mean)

            rms = float(np.sqrt(np.mean(y * y)))
            loudness_db = round(20.0 * math.log10(max(rms, 1e-9)), 2)

            return {
                "bpm": round(bpm, 1),
                "musical_key": musical_key,
                "loudness_db": loudness_db,
            }
        except Exception as exc:
            log.debug("DSP extraction skipped/failed: %s", exc)
            return {}
