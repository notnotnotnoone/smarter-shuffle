"""Configuration loader for the two-axis runtime x pipeline fuse box."""

from dataclasses import dataclass, field
import os
from typing import Any


DEFAULT_WEIGHTS = {
    "galaxy_proximity": 0.45,
    "stem_match": 0.20,
    "dsp_flow": 0.15,
    "vibe_axis": 0.20,
}


@dataclass
class PipelineConfig:
    mulan: bool = True
    flamingo: bool = False
    demucs: bool = False
    dsp: bool = True
    tiktok_canary: bool = True
    vibe_axes: bool = True


@dataclass
class AudioConfig:
    allow_yt_dlp: bool = False
    sample_rate: int = 24000
    duration_sec: int = 30


@dataclass
class BlendingConfig:
    audio_weight: float = 0.75
    text_weight: float = 0.25


@dataclass
class RerankerConfig:
    top_k: int = 50
    chaos: float = 0.2
    weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))


@dataclass
class ModalConfig:
    app_name: str = "spotify-galaxy-recommender"
    volume_name: str = "spotify-galaxy-vol"
    gpu: str = "T4"
    scaledown_window: int = 60
    idle_shutoff_sec: int = 300


@dataclass
class AppConfig:
    runtime: str = "local"  # "local" | "modal"
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    blending: BlendingConfig = field(default_factory=BlendingConfig)
    reranker: RerankerConfig = field(default_factory=RerankerConfig)
    modal: ModalConfig = field(default_factory=ModalConfig)

    def to_dict(self) -> dict[str, Any]:
        return {
            "runtime": self.runtime,
            "pipeline": vars(self.pipeline),
            "audio": vars(self.audio),
            "blending": vars(self.blending),
            "reranker": {
                "top_k": self.reranker.top_k,
                "chaos": self.reranker.chaos,
                "weights": dict(self.reranker.weights),
            },
            "modal": vars(self.modal),
        }


def _apply_dict(cfg: AppConfig, data: dict[str, Any]) -> AppConfig:
    if not isinstance(data, dict):
        return cfg
    if data.get("runtime") in ("local", "modal"):
        cfg.runtime = data["runtime"]

    p = data.get("pipeline")
    if isinstance(p, dict):
        for k in ("mulan", "flamingo", "demucs", "dsp", "tiktok_canary", "vibe_axes"):
            if k in p:
                setattr(cfg.pipeline, k, bool(p[k]))

    a = data.get("audio")
    if isinstance(a, dict):
        if "allow_yt_dlp" in a:
            cfg.audio.allow_yt_dlp = bool(a["allow_yt_dlp"])
        if "sample_rate" in a:
            cfg.audio.sample_rate = int(a["sample_rate"])
        if "duration_sec" in a:
            cfg.audio.duration_sec = int(a["duration_sec"])

    b = data.get("blending")
    if isinstance(b, dict):
        if "audio_weight" in b:
            cfg.blending.audio_weight = float(b["audio_weight"])
        if "text_weight" in b:
            cfg.blending.text_weight = float(b["text_weight"])

    r = data.get("reranker")
    if isinstance(r, dict):
        if "top_k" in r:
            cfg.reranker.top_k = int(r["top_k"])
        if "chaos" in r:
            cfg.reranker.chaos = float(r["chaos"])
        if isinstance(r.get("weights"), dict):
            for k, v in r["weights"].items():
                cfg.reranker.weights[k] = float(v)

    m = data.get("modal")
    if isinstance(m, dict):
        for k in ("app_name", "volume_name", "gpu"):
            if k in m:
                setattr(cfg.modal, k, str(m[k]))
        for k in ("scaledown_window", "idle_shutoff_sec"):
            if k in m:
                setattr(cfg.modal, k, int(m[k]))
    return cfg


def load_config(path: str | None = "config.yaml") -> AppConfig:
    """Load config.yaml if present, applying environment overrides."""
    cfg = AppConfig()
    if path and os.path.exists(path):
        try:
            import yaml  # type: ignore

            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            _apply_dict(cfg, data)
        except Exception:
            pass

    env_runtime = os.environ.get("SPOTIFY_ALGO_RUNTIME") or os.environ.get("RUNTIME")
    if env_runtime in ("local", "modal"):
        cfg.runtime = env_runtime

    # Never allow yt-dlp on cloud/modal runtime.
    if cfg.runtime == "modal":
        cfg.audio.allow_yt_dlp = False

    return cfg
