"""Read and update `.env`, the one place settings and secrets are saved."""

from __future__ import annotations

import os

from shuffle import paths


def read_env(path: str = paths.ENV) -> dict:
    out = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def save_env(updates: dict, path: str = paths.ENV) -> None:
    """Update keys in .env, keeping comments and unrelated lines."""
    lines = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    left = {k: str(v).replace("\r", "").replace("\n", "") for k, v in updates.items()}
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if "=" in line and key in left:
            lines[i] = f"{key}={left.pop(key)}"
    lines += [f"{k}={v}" for k, v in left.items()]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
