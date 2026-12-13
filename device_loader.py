"""Hardware auto-detection for local (MPS/CPU/CUDA) vs Modal (CUDA T4)."""

import os
from typing import Any


def detect_device() -> str:
    """Return 'cuda', 'mps', or 'cpu'. Never raises."""
    try:
        import torch  # type: ignore

        if torch.cuda.is_available():
            return "cuda"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


def configure_cpu_threads(max_threads: int | None = None) -> int:
    """Clamp PyTorch CPU threads to container/host core count."""
    n = max_threads or min(4, os.cpu_count() or 1)
    try:
        import torch  # type: ignore

        torch.set_num_threads(n)
    except Exception:
        pass
    return n


def get_torch_dtype(device: str):
    """Return appropriate torch dtype for the device (T4 Turing lacks native bf16)."""
    try:
        import torch  # type: ignore

        if device in ("cuda", "mps"):
            return torch.float16
        return torch.float32
    except Exception:
        return None


def get_quantization_config(device: str) -> Any:
    """Return 4-bit BitsAndBytesConfig on CUDA only; None on MPS/CPU."""
    if device != "cuda":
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
    except Exception:
        return None
