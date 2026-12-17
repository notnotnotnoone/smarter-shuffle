"""What is set up and what is left. Used by the setup page and `python start.py check`."""

from __future__ import annotations

import os
import re
import shutil

from shuffle import paths
from shuffle.config import load_config
from shuffle.envfile import read_env
from shuffle.setup import jobs

PORT = 27182
REDIRECT = f"http://127.0.0.1:{PORT}/callback"
DISCORD_KEYS = ("DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID", "DISCORD_OWNER_ID")


def set_runtime(mode: str, path: str = paths.CONFIG) -> None:
    """Change only the `runtime:` line, so the comments in config.yaml survive."""
    if mode not in ("local", "modal"):
        raise ValueError(f"Unsupported runtime: {mode}")
    text = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
    updated, count = re.subn(r"^(\s*runtime\s*:\s*)\S+", rf"\g<1>{mode}", text, count=1,
                             flags=re.MULTILINE)
    if count == 0:
        updated = f"runtime: {mode}\n" + text
    with open(path, "w", encoding="utf-8") as f:
        f.write(updated)


def read_state(env_path: str = paths.ENV, config_path: str = paths.CONFIG) -> dict:
    env = read_env(env_path)
    done = {
        # New-style apps only need a Client ID (PKCE); a secret is optional for older apps.
        "keys": bool(env.get("SPOTIFY_CLIENT_ID")),
        "signin": bool(env.get("SPOTIFY_REFRESH_TOKEN")),
        "playlist": bool(env.get("SEED_PLAYLIST_ID")),
    }
    return {
        "done": done,
        "ready": all(done.values()),
        "client_id": env.get("SPOTIFY_CLIENT_ID", ""),
        "has_secret": bool(env.get("SPOTIFY_CLIENT_SECRET")),
        "redirect_uri": env.get("SPOTIFY_REDIRECT_URI") or REDIRECT,
        "playlist_id": env.get("SEED_PLAYLIST_ID", ""),
        "runtime": load_config(config_path).runtime,
        "discord": all(env.get(k) for k in DISCORD_KEYS),
        "lastfm": bool(env.get("LASTFM_API_KEY")),
        "ui_built": os.path.isfile(os.path.join(paths.DIST, "index.html")),
        "node": bool(shutil.which("npm")),
        "modal": {"installed": jobs.has_modal(), "signed_in": jobs.modal_signed_in()},
    }


def checklist(state: dict) -> list[tuple[str, bool, bool]]:
    """(label, done, required) rows for the terminal."""
    return [
        ("Spotify app keys", state["done"]["keys"], True),
        ("Signed in to Spotify", state["done"]["signin"], True),
        ("Playlist chosen", state["done"]["playlist"], True),
        ("3D galaxy built", state["ui_built"], False),
        ("Discord phone remote", state["discord"], False),
        ("Last.fm key", state["lastfm"], False),
    ]
