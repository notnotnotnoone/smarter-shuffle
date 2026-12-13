"""NVIDIA Music Flamingo (nvidia/music-flamingo-2601-hf) audio critic extractor."""

import json
import re
from typing import Any

from extractors.base import Extractor
import device_loader

_FLAMINGO_MODEL = None

CRITIC_PROMPT = (
    "You are a music critic and internet-culture analyst. Listen to this 30-second clip "
    "for '{artist} - {title}' and respond with ONLY a valid JSON object containing these keys: "
    "genre (string), era (string), mood (string), vocal_style (string), "
    "instruments (list of strings), energy_curve (string), "
    "edit_potential_score (integer 1-10 for TikTok/velocity edit suitability), "
    "internet_culture_tags (list of strings), summary (1-2 sentence sonic & cultural description)."
)


def _load_flamingo(model_id: str = "nvidia/music-flamingo-2601-hf"):
    global _FLAMINGO_MODEL
    if _FLAMINGO_MODEL is not None:
        return _FLAMINGO_MODEL

    from transformers import AutoProcessor, MusicFlamingoForConditionalGeneration  # type: ignore

    device = device_loader.detect_device()
    dtype = device_loader.get_torch_dtype(device)
    quant_cfg = device_loader.get_quantization_config(device)

    kwargs: dict[str, Any] = {}
    if quant_cfg is not None:
        kwargs["quantization_config"] = quant_cfg
        kwargs["device_map"] = "auto"
    elif dtype is not None:
        kwargs["torch_dtype"] = dtype

    processor = AutoProcessor.from_pretrained(model_id)
    model = MusicFlamingoForConditionalGeneration.from_pretrained(model_id, **kwargs)
    if quant_cfg is None:
        model = model.to(device)
    model.eval()
    _FLAMINGO_MODEL = (model, processor, device)
    return _FLAMINGO_MODEL


def parse_critic_json(raw: str) -> dict[str, Any]:
    """Extract JSON object from model output, tolerating markdown fences."""
    if not raw:
        return {}
    text = raw.strip()
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not m:
        return {}
    try:
        parsed = json.loads(m.group(0))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


class FlamingoExtractor(Extractor):
    """Runs Music Flamingo 4-bit (CUDA) / fp16 (MPS) to produce strict critic JSON."""

    name = "flamingo"

    def __init__(self, model_id: str = "nvidia/music-flamingo-2601-hf", max_new_tokens: int = 320):
        self.model_id = model_id
        self.max_new_tokens = max_new_tokens

    def extract(self, audio_path: str | None, meta: dict[str, Any]) -> dict[str, Any]:
        if not audio_path:
            return {}
        try:
            import torch  # type: ignore

            model, processor, device = _load_flamingo(self.model_id)
            prompt = CRITIC_PROMPT.format(
                artist=meta.get("artist", "Unknown"),
                title=meta.get("title", "Unknown"),
            )
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "audio", "path": audio_path},
                        {"type": "text", "text": prompt},
                    ],
                }
            ]
            inputs = processor.apply_chat_template(
                messages,
                tokenize=True,
                add_generation_prompt=True,
                return_dict=True,
            ).to(device)
            with torch.no_grad():
                out_ids = model.generate(**inputs, max_new_tokens=self.max_new_tokens)
            gen_ids = out_ids[:, inputs["input_ids"].shape[1]:]
            decoded = processor.batch_decode(gen_ids, skip_special_tokens=True)[0]
            critic = parse_critic_json(decoded)
            if not critic:
                return {}
            summary = critic.get("summary") or (
                f"{critic.get('genre', '')} {critic.get('era', '')} "
                f"{critic.get('mood', '')} {' '.join(critic.get('internet_culture_tags', []))}"
            ).strip()
            return {"critic": critic, "critic_summary": summary}
        except Exception:
            return {}
