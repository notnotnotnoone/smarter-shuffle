"""DSP extractor: BPM, musical key, and loudness via librosa (0 MB VRAM)."""

from typing import Any

from extractors.base import Extractor

PITCH_CLASSES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


class DspExtractor(Extractor):
    """Extracts exact BPM, musical key, and RMS loudness on CPU."""

    name = "dsp"

    def extract(self, audio_path: str | None, meta: dict[str, Any]) -> dict[str, Any]:
        if not audio_path:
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
            key_idx = int(np.argmax(np.mean(chroma, axis=1)))
            key = PITCH_CLASSES[key_idx % 12]

            rms = float(np.sqrt(np.mean(y ** 2)))
            loudness_db = float(20.0 * np.log10(max(rms, 1e-6)))

            return {
                "dsp": {
                    "bpm": round(bpm, 2),
                    "key": key,
                    "loudness_db": round(loudness_db, 2),
                }
            }
        except Exception:
            return {}
