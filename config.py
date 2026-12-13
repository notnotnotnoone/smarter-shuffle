"""Fuse-box configuration loader for local vs Modal runtime and pipeline toggles."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import os

log = logging.getLogger(__name__)


@dataclass
class PipelineConfig:
    mulan: bool = True
    flamingo: bool = False
    demucs: bool = False
    dsp: bool = True
    tiktok_canary: bool = True
    vibe_axes: bool = True


@dataclass
class ModalConfig:
    app_name: str = "spotify-algo"
    volume_name: str = "spotify-algo-cache"
    gpu: str = "T4"
    cpu_cores: int = 4
    scaledown_window: int = 60
    idle_shutdown_minutes: int = 10


@dataclass
class RerankWeights:
    galaxy_proximity: float = 0.45
    stem_match: float = 0.20
    dsp_flow: float = 0.15
    vibe_axis: float = 0.20
    yt_rank: float = 0.15
    novelty: float = 0.10

    def as_dict(self) -> dict[str, float]:
        return {
            "galaxy_proximity": self.galaxy_proximity,
            "stem_match": self.stem_match,
            "dsp_flow": self.dsp_flow,
            "vibe_axis": self.vibe_axis,
            "yt_rank": self.yt_rank,
            "novelty": self.novelty,
        }


@dataclass
class DiscoveryConfig:
    pool_size_near: int = 10
    pool_size_mid: int = 6
    pool_size_far: int = 4
    pool_size_old: int = 8
    reach: float = 0.3   # chance a new pick jumps farther out
    blend: float = 0.33  # chance a pick is a song you already have
    use_ytmusic: bool = True
    use_lastfm: bool = True
    use_deezer: bool = True


@dataclass
class AppConfig:
    runtime: str = "local"  # "local" | "modal"
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    modal: ModalConfig = field(default_factory=ModalConfig)
    weights: RerankWeights = field(default_factory=RerankWeights)
    discovery: DiscoveryConfig = field(default_factory=DiscoveryConfig)

    @property
    def needs_gpu(self) -> bool:
        """True when any heavy GPU module (Flamingo or HTDemucs) is enabled."""
        return bool(self.pipeline.flamingo or self.pipeline.demucs)


def _parse_scalar(val: str):
    v = val.split("#", 1)[0].strip().strip('"').strip("'")
    low = v.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        pass
    return v


def _parse_simple_yaml(text: str) -> dict:
    """Zero-dependency fallback parser for flat/2-level config.yaml."""
    root: dict = {}
    section: str | None = None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        key, _, rest = line.strip().partition(":")
        key = key.strip()
        rest = rest.strip()
        if indent == 0:
            if not rest:
                root[key] = {}
                section = key
            else:
                root[key] = _parse_scalar(rest)
                section = None
        elif section is not None and isinstance(root.get(section), dict):
            root[section][key] = _parse_scalar(rest)
    return root


def load_config(path: str = "config.yaml") -> AppConfig:
    """Load config.yaml with optional env var overrides (SPOTIFY_ALGO_RUNTIME)."""
    data: dict = {}
    if path and os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                raw_text = f.read()
            try:
                import yaml  # type: ignore
                parsed = yaml.safe_load(raw_text)
                if isinstance(parsed, dict):
                    data = parsed
            except Exception:
                data = _parse_simple_yaml(raw_text)
        except Exception as exc:
            log.warning("Failed to read %s, using defaults: %s", path, exc)

    runtime = str(os.environ.get("SPOTIFY_ALGO_RUNTIME", data.get("runtime", "local"))).strip().lower()
    if runtime not in ("local", "modal"):
        runtime = "local"

    p_raw = data.get("pipeline") or {}
    pipeline = PipelineConfig(
        mulan=bool(p_raw.get("mulan", True)),
        flamingo=bool(p_raw.get("flamingo", False)),
        demucs=bool(p_raw.get("demucs", False)),
        dsp=bool(p_raw.get("dsp", True)),
        tiktok_canary=bool(p_raw.get("tiktok_canary", True)),
        vibe_axes=bool(p_raw.get("vibe_axes", True)),
    )

    m_raw = data.get("modal") or {}
    modal = ModalConfig(
        app_name=str(m_raw.get("app_name", "spotify-algo")),
        volume_name=str(m_raw.get("volume_name", "spotify-algo-cache")),
        gpu=str(m_raw.get("gpu", "T4")),
        cpu_cores=int(m_raw.get("cpu_cores", 4)),
        scaledown_window=int(m_raw.get("scaledown_window", 60)),
        idle_shutdown_minutes=int(m_raw.get("idle_shutdown_minutes", 10)),
    )

    w_raw = data.get("weights") or {}
    weights = RerankWeights(
        galaxy_proximity=float(w_raw.get("galaxy_proximity", 0.45)),
        stem_match=float(w_raw.get("stem_match", 0.20)),
        dsp_flow=float(w_raw.get("dsp_flow", 0.15)),
        vibe_axis=float(w_raw.get("vibe_axis", 0.20)),
        yt_rank=float(w_raw.get("yt_rank", 0.15)),
        novelty=float(w_raw.get("novelty", 0.10)),
    )

    d_raw = data.get("discovery") or {}
    base = DiscoveryConfig()
    discovery = DiscoveryConfig(**{
        name: type(default)(d_raw.get(name, default))
        for name, default in vars(base).items()
    })

    return AppConfig(runtime=runtime, pipeline=pipeline, modal=modal, weights=weights,
                     discovery=discovery)
