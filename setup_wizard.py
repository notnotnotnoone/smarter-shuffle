"""Smarter Shuffle: complete, zero-dependency interactive setup wizard CLI.

    python setup_wizard.py          # guided setup (Local or Modal, Spotify, extras)
    python setup_wizard.py --check  # show what's configured and what's left

Safe to re-run at any time. Saves secrets to .env (gitignored) and runtime to config.yaml.
"""

from __future__ import annotations

import argparse
import getpass
import importlib.util
import os
import re
import shutil
import subprocess
import sys

import setup_modal as sm
from discord_check import SETUP_HELP, check_discord
from spotify_check import check_keys, check_playlist

ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(ROOT, ".env")
CONFIG_PATH = os.path.join(ROOT, "config.yaml")
FRONTEND_DIR = os.path.join(ROOT, "frontend")

CORE_MODULES = (
    ("spotipy", "spotipy"),
    ("yaml", "pyyaml"),
    ("requests", "requests"),
    ("numpy", "numpy"),
    ("ytmusicapi", "ytmusicapi"),
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("httpx", "httpx"),
    ("umap", "umap-learn"),
    ("sklearn", "scikit-learn"),
)


def missing_core_packages() -> list[str]:
    return [pkg for mod, pkg in CORE_MODULES if importlib.util.find_spec(mod) is None]


def has_frontend_deps() -> bool:
    return os.path.isdir(os.path.join(FRONTEND_DIR, "node_modules"))


def get_runtime(path: str = CONFIG_PATH) -> str:
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^\s*runtime\s*:\s*([A-Za-z]+)", line)
                if m and m.group(1).lower() in ("local", "modal"):
                    return m.group(1).lower()
    return "local"


def set_runtime(mode: str, path: str = CONFIG_PATH) -> None:
    if mode not in ("local", "modal"):
        raise ValueError(f"Unsupported runtime: {mode}")
    if not os.path.isfile(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"runtime: {mode}\n")
        return
    with open(path, encoding="utf-8") as f:
        text = f.read()
    updated, count = re.subn(
        r"^(\s*runtime\s*:\s*)\S+",
        rf"\g<1>{mode}",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if count == 0:
        updated = f"runtime: {mode}\n" + text
    with open(path, "w", encoding="utf-8") as f:
        f.write(updated)


def _yes(question: str, default: bool = True) -> bool:
    hint = "[Y/n]" if default else "[y/N]"
    ans = input(f"{question} {hint} ").strip().lower()
    if not ans:
        return default
    return ans in ("y", "yes")


def _mask(val: str) -> str:
    if len(val) <= 8:
        return "*" * len(val)
    return f"{val[:4]}...{val[-4:]}"


def _step(n: int, total: int, title: str) -> None:
    print(f"\n[{n}/{total}] {title}")


def _prompt_nonempty(label: str, secret: bool = False) -> str:
    while True:
        val = (getpass.getpass(f"{label}: ") if secret else input(f"{label}: ")).strip()
        if val:
            return val
        print("Value cannot be empty.")


def _prompt_int(label: str) -> str:
    while True:
        val = input(f"{label}: ").strip()
        if val.isdigit():
            return val
        print("Please enter a numeric ID (digits only).")


def _install_python_deps() -> None:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-r", os.path.join(ROOT, "requirements.txt")],
        cwd=ROOT,
        check=True,
    )
    importlib.invalidate_caches()


def _install_frontend_deps() -> None:
    npm = shutil.which("npm")
    if not npm:
        print("npm not found on PATH; skipping frontend install.")
        return
    subprocess.run([npm, "install"], cwd=FRONTEND_DIR, check=True)


def has_built_ui() -> bool:
    return os.path.isfile(os.path.join(FRONTEND_DIR, "dist", "index.html"))


def _build_frontend() -> None:
    npm = shutil.which("npm")
    if not npm:
        return
    subprocess.run([npm, "install"], cwd=FRONTEND_DIR, check=True)
    subprocess.run([npm, "run", "build"], cwd=FRONTEND_DIR, check=True)


def status(env: dict, runtime: str | None = None) -> list[tuple[str, bool]]:
    mode = runtime or get_runtime()
    items = [
        ("Core Python packages installed", not missing_core_packages()),
        (f"Run mode set ({mode})", True),
        ("Spotify app keys (.env)", bool(env.get("SPOTIFY_CLIENT_ID") and env.get("SPOTIFY_CLIENT_SECRET"))),
        ("Signed in to Spotify", bool(env.get("SPOTIFY_REFRESH_TOKEN"))),
        ("Seed playlist chosen", bool(env.get("SEED_PLAYLIST_ID"))),
    ]
    if mode == "modal":
        items.append(("Modal package installed", sm.has_modal()))
        items.append(("Signed in to Modal", sm.modal_logged_in()))
    else:
        if os.path.isfile(os.path.join(FRONTEND_DIR, "package.json")):
            items.append(("3D Galaxy UI built (optional)", has_built_ui()))
    items.append((
        "Discord phone remote (optional)",
        bool(env.get("DISCORD_BOT_TOKEN") and env.get("DISCORD_CHANNEL_ID") and env.get("DISCORD_OWNER_ID")),
    ))
    items.append(("Last.fm API key (optional)", bool(env.get("LASTFM_API_KEY"))))
    return items


def print_status() -> None:
    env = sm.read_env(ENV_PATH)
    mode = get_runtime()
    print(f"Smarter Shuffle setup status (mode: {mode})\n")
    items = status(env, mode)
    required_left = 0
    for label, done in items:
        mark = "x" if done else " "
        print(f"  [{mark}] {label}")
        if not done and "(optional)" not in label:
            required_left += 1
    if required_left:
        print(f"\n{required_left} required item(s) left. Run: python setup_wizard.py")
    else:
        print("\nReady! Run `python setup_wizard.py` to launch, deploy, or update settings.")


def _configure_spotify_keys(env: dict) -> dict:
    env.setdefault("SPOTIFY_REDIRECT_URI", sm.DEFAULT_REDIRECT)
    has_keys = bool(env.get("SPOTIFY_CLIENT_ID") and env.get("SPOTIFY_CLIENT_SECRET"))
    if has_keys:
        print(f"Found keys in .env (Client ID: {_mask(env['SPOTIFY_CLIENT_ID'])}).")
        if _yes("Keep existing Spotify keys?", default=True):
            return env
    print("1) Open https://developer.spotify.com/dashboard and click Create app (any name).")
    print(f"2) Set its Redirect URI to EXACTLY this (127.0.0.1, not localhost), then click Save:\n     {env['SPOTIFY_REDIRECT_URI']}")
    print("3) Open the app's Settings and copy the Client ID and Client secret.")
    while True:
        env["SPOTIFY_CLIENT_ID"] = _prompt_nonempty("Spotify Client ID")
        env["SPOTIFY_CLIENT_SECRET"] = _prompt_nonempty("Spotify Client Secret (hidden)", secret=True)
        ok, msg, token = check_keys(env["SPOTIFY_CLIENT_ID"], env["SPOTIFY_CLIENT_SECRET"])
        print(("OK: " if ok else "FAILED: ") + msg)
        env["_CHECK_TOKEN"] = token or ""
        if ok:
            break
    custom_uri = input(f"Redirect URI [{env['SPOTIFY_REDIRECT_URI']}] (press Enter to keep): ").strip()
    if custom_uri:
        env["SPOTIFY_REDIRECT_URI"] = custom_uri
    sm.save_env(
        {
            "SPOTIFY_CLIENT_ID": env["SPOTIFY_CLIENT_ID"],
            "SPOTIFY_CLIENT_SECRET": env["SPOTIFY_CLIENT_SECRET"],
            "SPOTIFY_REDIRECT_URI": env["SPOTIFY_REDIRECT_URI"],
        },
        ENV_PATH,
    )
    return env


def _configure_spotify_auth(env: dict) -> dict:
    if env.get("SPOTIFY_REFRESH_TOKEN"):
        print("Already signed in to Spotify.")
        if _yes("Keep existing Spotify sign-in?", default=True):
            return env
    print("Opening browser for Spotify authorization...")
    env["SPOTIFY_REFRESH_TOKEN"] = sm.spotify_refresh_token(env)
    sm.save_env({"SPOTIFY_REFRESH_TOKEN": env["SPOTIFY_REFRESH_TOKEN"]}, ENV_PATH)
    return env


def _configure_seed_playlist(env: dict) -> dict:
    if env.get("SEED_PLAYLIST_ID"):
        print(f"Current seed playlist ID: {env['SEED_PLAYLIST_ID']}")
        if _yes("Keep this seed playlist?", default=True):
            return env
    print("The seed playlist is your taste sample: the engine learns from it and takes over the queue")
    print("whenever you play it. In Spotify: right-click the playlist > Share > Copy link.")
    pid = None
    while not pid:
        pid = sm.playlist_id(input("Paste playlist link, URI, or ID: "))
        if not pid:
            print("That doesn't look like a Spotify playlist link or 22-char ID.")
    print("  " + check_playlist(pid, env.get("_CHECK_TOKEN"))[1])
    env["SEED_PLAYLIST_ID"] = pid
    sm.save_env({"SEED_PLAYLIST_ID": pid}, ENV_PATH)
    return env


def _setup_discord() -> bool:
    """Collect Discord values, save them, and verify with a real test message. Loops until it works or you skip."""
    while True:
        token = _prompt_nonempty("Discord Bot Token (hidden)", secret=True)
        channel_id = _prompt_int("Discord Channel ID")
        owner_id = _prompt_int("Your Discord User ID")
        sm.save_env(
            {"DISCORD_BOT_TOKEN": token, "DISCORD_CHANNEL_ID": channel_id, "DISCORD_OWNER_ID": owner_id},
            ENV_PATH,
        )
        print("Sending a test message to your channel...")
        ok, msg = check_discord(token, channel_id, owner_id)
        print(("OK: " if ok else "FAILED: ") + msg)
        if ok:
            return True
        if not _yes("Re-enter the Discord values?", default=True):
            print("Saved anyway. Re-test later with: python setup_wizard.py --test-discord")
            return False


def test_discord() -> bool:
    env = sm.read_env(ENV_PATH)
    token, ch, owner = (env.get(k) for k in ("DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID", "DISCORD_OWNER_ID"))
    if not (token and ch and owner):
        print("Discord isn't configured yet. Run: python setup_wizard.py")
        return False
    ok, msg = check_discord(token, ch, owner)
    print(("OK: " if ok else "FAILED: ") + msg)
    return ok


def _configure_extras(env: dict) -> dict:
    has_discord = bool(
        env.get("DISCORD_BOT_TOKEN") and env.get("DISCORD_CHANNEL_ID") and env.get("DISCORD_OWNER_ID")
    )
    if has_discord:
        print("Discord phone remote is already configured.")
    elif _yes("Set up optional Discord phone remote?", default=False):
        print(SETUP_HELP)
        _setup_discord()

    if env.get("LASTFM_API_KEY"):
        print("Last.fm API key is already configured.")
    elif _yes("Add optional Last.fm API key (for wider mid/far discovery)?", default=False):
        key = _prompt_nonempty("Last.fm API Key (hidden)", secret=True)
        sm.save_env({"LASTFM_API_KEY": key}, ENV_PATH)
    return sm.read_env(ENV_PATH)


def _finish_modal() -> None:
    if not sm.has_modal():
        if not _yes("Modal package is not installed. Install `modal` now?", default=True):
            print("Saved .env and config.yaml. Install `modal` later to deploy.")
            return
        subprocess.run([sys.executable, "-m", "pip", "install", "modal"], cwd=ROOT, check=True)
        importlib.invalidate_caches()

    if not sm.modal_logged_in():
        print("Opening browser to sign in to Modal...")
        sm.modal_cli("setup")

    if _yes("Upload .env secrets and deploy to Modal now?", default=True):
        sm.modal_cli("secret", "create", sm.SECRET_NAME, "--from-dotenv", ENV_PATH, "--force")
        sm.modal_cli("deploy", "modal_app.py")
        print("\nDone! Play your seed playlist in Spotify to start.")
        print("Stop anytime with: python -m modal app stop spotify-algo")
    else:
        print("\nSaved! Deploy later with: python setup_wizard.py")


def _finish_local() -> None:
    has_ui_src = os.path.isfile(os.path.join(FRONTEND_DIR, "package.json"))
    if has_ui_src and not has_built_ui():
        if not shutil.which("npm"):
            print("\nNode.js/npm not found, so the 3D UI can't be built. Install Node from https://nodejs.org")
            print("and re-run this wizard, or use the desktop GUI (option 3).")
        elif _yes("Build the 3D Song Galaxy UI now (one-time, ~1 min)?", default=True):
            _build_frontend()

    print("\nSetup complete! What now?")
    print("  1) Open the 3D Song Galaxy (recommended)   -> http://127.0.0.1:8787")
    print("  2) Run headless in this terminal            (python main.py)")
    print("  3) Desktop GUI launcher                     (python app_gui.py)")
    print("  4) Analyze my seed playlist first           (scripts/backfill.py --limit 50)")
    print("  5) Exit")
    choice = input("Choice [1-5, default 1]: ").strip() or "1"

    if choice == "1":
        print("Starting. Your browser will open; press Ctrl+C here to stop.")
        subprocess.run([sys.executable, "server.py"], cwd=ROOT, check=True)
    elif choice == "2":
        subprocess.run([sys.executable, "main.py"], cwd=ROOT, check=True)
    elif choice == "3":
        subprocess.run([sys.executable, "app_gui.py"], cwd=ROOT, check=True)
    elif choice == "4":
        subprocess.run([sys.executable, os.path.join("scripts", "backfill.py"), "--limit", "50"], cwd=ROOT, check=True)
    else:
        print("\nNext time, just run:  python server.py   (open http://127.0.0.1:8787)")


def run_wizard(forced_mode: str | None = None) -> None:
    total = 7
    print("Smarter Shuffle — Setup Wizard")
    print("Saves configuration to .env and config.yaml. Safe to re-run anytime.")

    _step(1, total, "Python dependencies")
    missing = missing_core_packages()
    if not missing:
        print("Core packages already installed.")
    else:
        print(f"Missing packages: {', '.join(missing)}")
        if not _yes("Install requirements.txt now?", default=True):
            sys.exit("Install requirements first with: pip install -r requirements.txt")
        _install_python_deps()

    _step(2, total, "Run mode (config.yaml)")
    current_mode = get_runtime()
    if forced_mode:
        mode = forced_mode
        print(f"Using mode: {mode}")
    else:
        print("  1) Local  — run on this computer (3D Song Galaxy UI, desktop GUI, or CLI)")
        print("  2) Modal  — 24/7 cloud cron + T4 GPU on demand")
        default_num = "2" if current_mode == "modal" else "1"
        raw = input(f"Choose mode [1/2] (default {default_num}: {current_mode}): ").strip()
        if raw == "1":
            mode = "local"
        elif raw == "2":
            mode = "modal"
        else:
            mode = current_mode
    set_runtime(mode, CONFIG_PATH)
    print(f"config.yaml runtime set to: {mode}")

    env = sm.read_env(ENV_PATH)

    _step(3, total, "Spotify app keys")
    env = _configure_spotify_keys(env)

    _step(4, total, "Spotify sign-in")
    env = _configure_spotify_auth(env)

    _step(5, total, "Seed playlist")
    env = _configure_seed_playlist(env)

    _step(6, total, "Optional integrations (Discord remote & Last.fm)")
    _configure_extras(env)

    _step(7, total, "Deploy or launch")
    if mode == "modal":
        _finish_modal()
    else:
        _finish_local()


def main() -> None:
    parser = argparse.ArgumentParser(description="Interactive setup wizard for Smarter Shuffle.")
    parser.add_argument("--check", action="store_true", help="Show setup status and exit")
    parser.add_argument("--test-discord", action="store_true", help="Send a Discord test message and exit")
    parser.add_argument("--mode", choices=("local", "modal"), help="Pre-select run mode")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.check:
        print_status()
        return
    if args.test_discord:
        sys.exit(0 if test_discord() else 1)
    try:
        run_wizard(forced_mode=args.mode)
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped. Progress saved to .env / config.yaml; re-run anytime to continue.")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"\nCommand failed (exit {exc.returncode}). Fix the error above and re-run.")


if __name__ == "__main__":
    main()
