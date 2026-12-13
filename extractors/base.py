"""Abstract Extractor interface and fault-tolerant pipeline runner."""

from abc import ABC, abstractmethod
from typing import Any


class Extractor(ABC):
    """Base class for all audio/metadata feature extractors."""

    name: str = "base"

    @abstractmethod
    def extract(self, audio_path: str | None, meta: dict[str, Any]) -> dict[str, Any]:
        """Extract features from a 30s audio clip and track metadata.

        Must never raise on missing dependencies or transient errors;
        return {} when unavailable.
        """
        raise NotImplementedError


def run_extractors(
    audio_path: str | None,
    meta: dict[str, Any],
    extractors: list[Extractor],
) -> dict[str, Any]:
    """Run enabled extractors sequentially, merging outputs safely."""
    merged: dict[str, Any] = {}
    for ext in extractors:
        try:
            out = ext.extract(audio_path, meta)
            if isinstance(out, dict):
                merged.update(out)
        except Exception:
            continue
    return merged
