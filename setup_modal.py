"""smarter-shuffle: put it on Modal with one command.

    python setup_modal.py           # guided setup; only asks for what's missing
    python setup_modal.py --check   # show what's done and what's left

Safe to re-run at any time. Everything it collects is saved to .env (gitignored).
"""

import argparse
import getpass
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


def step(n: int, title: str) -> None:
    print(f"\nStep {n}/6: {title}")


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


def run_setup() -> None:
    print("smarter-shuffle. actually find new songs")
    env = read_env()

    step(1, "Modal package")
    if has_modal():
        print("Already installed.")
    else:
        if not yes("Install it now with pip?"):
            sys.exit("Setup needs the modal package.")
        subprocess.run([sys.executable, "-m", "pip", "install", "modal", "spotipy"], check=True)
        importlib.invalidate_caches()

    step(2, "Modal account")
    if modal_logged_in():
        print("Already signed in.")
    else:
        print("A browser window will open. Sign in or create a free account.")
        modal_cli("setup")

    step(3, "Spotify app keys")
    env.setdefault("SPOTIFY_REDIRECT_URI", DEFAULT_REDIRECT)
    if env.get("SPOTIFY_CLIENT_ID") and env.get("SPOTIFY_CLIENT_SECRET"):
        print("Found in .env.")
    else:
        print("Create an app at https://developer.spotify.com/dashboard")
        print(f"and add this Redirect URI to it: {env['SPOTIFY_REDIRECT_URI']}")
        env["SPOTIFY_CLIENT_ID"] = input("Client ID: ").strip()
        env["SPOTIFY_CLIENT_SECRET"] = getpass.getpass("Client secret (hidden): ").strip()
        if not env["SPOTIFY_CLIENT_ID"] or not env["SPOTIFY_CLIENT_SECRET"]:
            sys.exit("Both values are required. Run this again when you have them.")
    save_env({k: env[k] for k in
              ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REDIRECT_URI")})

    step(4, "Spotify sign-in")
    if env.get("SPOTIFY_REFRESH_TOKEN"):
        print("Already signed in.")
    else:
        print("A browser window will open. Click Agree.")
        env["SPOTIFY_REFRESH_TOKEN"] = spotify_refresh_token(env)
        save_env({"SPOTIFY_REFRESH_TOKEN": env["SPOTIFY_REFRESH_TOKEN"]})

    step(5, "Seed playlist")
    if env.get("SEED_PLAYLIST_ID"):
        print(f"Using {env['SEED_PLAYLIST_ID']} (edit .env to change it).")
    else:
        print("The recommender steers only while you play this playlist.")
        pid = None
        while not pid:
            pid = playlist_id(input("Paste its link (Share > Copy link): "))
            if not pid:
                print("That doesn't look like a playlist link.")
        env["SEED_PLAYLIST_ID"] = pid
        save_env({"SEED_PLAYLIST_ID": pid})

    step(6, "Deploy")
    print("This uploads your keys as a Modal secret and deploys the app. It then")
    print("checks Spotify once a minute on your Modal account until you stop it.")
    if not yes("Deploy now?"):
        print("Stopped before deploying. Run this again when ready.")
        return
    modal_cli("secret", "create", SECRET_NAME, "--from-dotenv", ENV_PATH, "--force")
    modal_cli("deploy", "modal_app.py")
    print("\nDone. Play your seed playlist and it takes over from the second song.")
    print("To turn it off:  python -m modal app stop spotify-algo")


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
    try:
        run_setup()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped. Your progress is saved; run this again to continue.")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"\nThat command failed (exit {exc.returncode}). "
                 "Fix the error above and run this again.")


if __name__ == "__main__":
    main()
