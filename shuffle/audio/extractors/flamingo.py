"""NVIDIA Music Flamingo (nvidia/music-flamingo-2601-hf) 4-bit audio critic.

Takes a 30-second audio clip + Artist/Track/Canary metadata and returns a strict
JSON breakdown: subgenre, era, vocal style, lyric mood, energy curve,
edit_potential_score (1-10), internet_culture_tags, and vibe_summary.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from shuffle.audio.device_loader import detect_device, get_bnb_4bit_config, get_torch_dtype
from shuffle.audio.extractors.base import Extractor

log = logging.getLogger(__name__)

MODEL_ID = "nvidia/music-flamingo-2601-hf"

CRITIC_SYSTEM_PROMPT = (
    "You are an expert music critic and internet culture analyst. "
    "Listen to the 30-second audio clip and inspect the provided track metadata. "
    "Respond ONLY with a single valid JSON object containing these exact keys: "
    "subgenre (string), era (string), vocal_style (string), lyric_mood (string), "
    "energy_curve (string), edit_potential_score (integer 1-10 for TikTok/short-form "
    "edit audio anatomy such as dramatic buildup, heavy bass drop, clean flash-cut transients), "
    "internet_culture_tags (array of short strings), and vibe_summary (1-2 dense sentences "
    "describing sound, production texture, mood, and cultural vibe)."
)


def parse_critic_json(raw_text: str) -> dict[str, Any] | None:
    """Extract and parse a JSON object from model output (handles markdown fences / CoT)."""
    if not raw_text:
        return None
    text = raw_text.strip()
    # Strip ```json ... ``` fences if present.
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        # Take the last top-level {...} block (handles CoT reasoning before JSON).
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


class MusicFlamingoExtractor(Extractor):
    name = "flamingo"

    def __init__(self, model_id: str = MODEL_ID, max_cpu_threads: int = 4, max_new_tokens: int = 320):
        self.model_id = model_id
        self.max_cpu_threads = max_cpu_threads
        self.max_new_tokens = max_new_tokens
        self._model: Any = None
        self._processor: Any = None
        self._unavailable = False

    def _ensure_loaded(self) -> bool:
        if self._model is not None:
            return True
        if self._unavailable:
            return False
        spec = detect_device(prefer_4bit=True, max_cpu_threads=self.max_cpu_threads)
        if spec.device == "cpu":
            log.warning(
                "Music Flamingo is running on CPU — this will be slow. "
                "Disable pipeline.flamingo in config.yaml or run with runtime: modal."
            )
        try:
            from transformers import AutoProcessor, MusicFlamingoForConditionalGeneration  # type: ignore

            kwargs: dict[str, Any] = {}
            bnb = get_bnb_4bit_config(spec)
            if bnb is not None:
                kwargs["quantization_config"] = bnb
                kwargs["device_map"] = "auto"
            else:
                dtype = get_torch_dtype(spec)
                if dtype is not None:
                    kwargs["torch_dtype"] = dtype

            self._processor = AutoProcessor.from_pretrained(self.model_id)
            self._model = MusicFlamingoForConditionalGeneration.from_pretrained(self.model_id, **kwargs)
            if "device_map" not in kwargs:
                self._model = self._model.to(spec.device)
            self._model.eval()
            log.info("Loaded %s on %s (4bit=%s)", self.model_id, spec.device, spec.use_4bit)
            return True
        except Exception as exc:
            log.warning("Music Flamingo unavailable (%s); skipping critic", exc)
            self._unavailable = True
            return False

    def _build_user_text(self, meta: dict[str, Any], ctx: dict[str, Any]) -> str:
        title = meta.get("title", "Unknown")
        artist = meta.get("artist", "Unknown")
        parts = [f"Track: {artist} - {title}"]
        canary = ctx.get("tiktok_canary") or {}
        if canary.get("slowed_count"):
            parts.append(f"Deezer slowed/sped-up knockoffs found: {canary['slowed_count']}")
        if canary.get("lastfm_tags"):
            parts.append(f"Last.fm crowd tags: {', '.join(canary['lastfm_tags'][:8])}")
        dsp = ctx.get("dsp") or {}
        if dsp.get("bpm"):
            parts.append(f"Measured BPM: {dsp['bpm']:.1f}, Key: {dsp.get('musical_key', 'unknown')}")
        parts.append(CRITIC_SYSTEM_PROMPT)
        return "\n".join(parts)

    def extract(
        self,
        audio_path: str | None,
        meta: dict[str, Any],
        ctx: dict[str, Any],
    ) -> dict[str, Any]:
        if not audio_path or not os.path.isfile(audio_path):
            return {}
        if not self._ensure_loaded():
            return {}
        try:
            import torch  # type: ignore

            prompt = self._build_user_text(meta, ctx)
            conversation = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "audio", "path": audio_path},
                    ],
                }
            ]
            inputs = self._processor.apply_chat_template(
                conversation,
                tokenize=True,
                add_generation_prompt=True,
                return_dict=True,
            ).to(self._model.device)
            with torch.no_grad():
                out_ids = self._model.generate(**inputs, max_new_tokens=self.max_new_tokens)
            gen_ids = out_ids[:, inputs["input_ids"].shape[1] :]
            decoded = self._processor.batch_decode(gen_ids, skip_special_tokens=True)[0]
            parsed = parse_critic_json(decoded)
            return parsed or {"vibe_summary": decoded.strip()[:400]}
        except Exception as exc:
            log.warning("Music Flamingo inference failed: %s", exc)
            return {}
