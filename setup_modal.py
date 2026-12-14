"""smarter-shuffle: put it on Modal with one command.

    python setup_modal.py           # shortcut for: python setup_wizard.py --mode modal
    python setup_modal.py --check   # show what's done and what's left

Safe to re-run at any time. Everything it collects is saved to .env (gitignored).
"""

import argparse
import importlib.util
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(ROOT, ".env")
SECRET_NAME = "spotify-algo-secrets"
DEFAULT_REDIRECT = "http://127.0.0.1:8888/callback"


def read_env(path: str = ENV_PATH) -> dict:
    out = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def save_env(updates: dict, path: str = ENV_PATH) -> None:
    """Update keys in .env, keeping comments and unrelated lines."""
    lines = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    left = dict(updates)
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if "=" in line and key in left:
            lines[i] = f"{key}={left.pop(key)}"
    lines += [f"{k}={v}" for k, v in left.items()]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def playlist_id(text: str) -> str | None:
    """Accept a playlist link, spotify: URI, or bare ID."""
    text = text.strip()
    m = re.search(r"playlist[/:]([A-Za-z0-9]{22})", text)
    if m:
        return m.group(1)
    return text if re.fullmatch(r"[A-Za-z0-9]{22}", text) else None


def has_modal() -> bool:
    return importlib.util.find_spec("modal") is not None


def modal_logged_in() -> bool:
    if os.environ.get("MODAL_TOKEN_ID"):
        return True
    path = os.environ.get("MODAL_CONFIG_PATH") or os.path.expanduser("~/.modal.toml")
    return os.path.isfile(path)


def status(env: dict) -> list[tuple[str, bool]]:
    return [
        ("Modal installed", has_modal()),
        ("Signed in to Modal", modal_logged_in()),
        ("Spotify app keys", bool(env.get("SPOTIFY_CLIENT_ID") and env.get("SPOTIFY_CLIENT_SECRET"))),
        ("Signed in to Spotify", bool(env.get("SPOTIFY_REFRESH_TOKEN"))),
        ("Seed playlist chosen", bool(env.get("SEED_PLAYLIST_ID"))),
    ]


def modal_cli(*args: str) -> None:
    env = {**os.environ, "PYTHONUTF8": "1"}  # Modal's output breaks cp1252 consoles
    subprocess.run([sys.executable, "-m", "modal", *args], cwd=ROOT, env=env, check=True)


def yes(question: str) -> bool:
    return input(f"{question} [Y/n] ").strip().lower() in ("", "y", "yes")


def spotify_refresh_token(env: dict) -> str:
    from spotipy.oauth2 import SpotifyOAuth

    from main import SCOPE

    auth = SpotifyOAuth(
        client_id=env["SPOTIFY_CLIENT_ID"],
        client_secret=env["SPOTIFY_CLIENT_SECRET"],
        redirect_uri=env["SPOTIFY_REDIRECT_URI"],
        scope=SCOPE,
        cache_path=os.path.join(ROOT, ".cache"),
    )
    auth.get_access_token(as_dict=False)  # opens the browser if needed
    return auth.cache_handler.get_cached_token()["refresh_token"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="show progress, change nothing")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.check:
        items = status(read_env())
        for label, done in items:
            print(f"[{'x' if done else ' '}] {label}")
        left = sum(not done for _, done in items)
        print(f"\n{left} left. Run: python setup_modal.py" if left
              else "\nReady. Run python setup_modal.py to deploy or redeploy.")
        return
    import setup_wizard  # one guided flow for everything; this is just the "Modal" shortcut

    sys.argv = [sys.argv[0], "--mode", "modal"]
    setup_wizard.main()


if __name__ == "__main__":
    main()
