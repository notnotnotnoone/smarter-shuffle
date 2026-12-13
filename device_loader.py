"""Hardware auto-switch for CUDA (Modal / PC), MPS (Apple Silicon), and CPU.

Prevents CUDA-only bitsandbytes crashes on MacBooks and prevents PyTorch
from spawning 64 threads inside a 4-vCPU Modal container.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeviceSpec:
    device: str          # "cuda" | "mps" | "cpu"
    dtype_name: str      # "float16" | "float32"
    use_4bit: bool       # True only on CUDA when bitsandbytes is available
    cpu_threads: int


def configure_cpu_threads(max_threads: int = 4) -> int:
    """Cap PyTorch CPU thread count to match container vCPUs."""
    count = max(1, min(max_threads, os.cpu_count() or max_threads))
    try:
        import torch  # type: ignore
        torch.set_num_threads(count)
    except Exception:
        pass
    return count


def detect_device(prefer_4bit: bool = True, max_cpu_threads: int = 4) -> DeviceSpec:
    """Detect best available torch device and safe quantization settings."""
    threads = configure_cpu_threads(max_cpu_threads)
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            has_bnb = False
            if prefer_4bit:
                try:
                    import bitsandbytes  # type: ignore  # noqa: F401
                    has_bnb = True
                except Exception:
                    has_bnb = False
            # T4 (Turing) does not support native bfloat16 -> always use float16.
            return DeviceSpec(
                device="cuda",
                dtype_name="float16",
                use_4bit=has_bnb,
                cpu_threads=threads,
            )

        mps = getattr(getattr(torch, "backends", None), "mps", None)
        if mps is not None and mps.is_available():
            return DeviceSpec(
                device="mps",
                dtype_name="float16",
                use_4bit=False,
                cpu_threads=threads,
            )
    except Exception as exc:
        log.debug("Torch device detection fell back to CPU: %s", exc)

    return DeviceSpec(
        device="cpu",
        dtype_name="float32",
        use_4bit=False,
        cpu_threads=threads,
    )


def get_torch_dtype(spec: DeviceSpec):
    """Resolve DeviceSpec.dtype_name to a torch.dtype (None if torch unavailable)."""
    try:
        import torch  # type: ignore
        return torch.float16 if spec.dtype_name == "float16" else torch.float32
    except Exception:
        return None


def get_bnb_4bit_config(spec: DeviceSpec):
    """Build a T4-safe BitsAndBytesConfig (float16 compute) when CUDA+bnb is active."""
    if not spec.use_4bit:
        return None
    try:
        import torch  # type: ignore
        from transformers import BitsAndBytesConfig  # type: ignore

        return BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16,
        )
    except Exception as exc:
        log.debug("BitsAndBytesConfig unavailable: %s", exc)
        return None
