"""`python -m shuffle [command]`. Most people never need this: `start.py` runs it."""

from __future__ import annotations

import argparse
import logging
import os
import sys

from shuffle import paths
from shuffle.envfile import read_env


def check() -> int:
    from shuffle.setup import state

    now = state.read_state()
    print(f"\nSmarter Shuffle setup (runs: {'in the cloud' if now['runtime'] == 'modal' else 'on this computer'})\n")
    for label, done, required in state.checklist(now):
        print(f"  [{'x' if done else ' '}] {label}{'' if required else '  (optional)'}")
    print("\nReady." if now["ready"] else "\nNot finished. Run start.py and follow the setup page.")
    return 0 if now["ready"] else 1


def test_discord() -> int:
    from shuffle.remote.discord_check import check_discord
    from shuffle.setup import state

    env = read_env()
    values = [env.get(k) for k in state.DISCORD_KEYS]
    if not all(values):
        print("Discord isn't set up yet. Add it on the setup page.")
        return 1
    ok, message = check_discord(*values)
    print(("OK: " if ok else "FAILED: ") + message)
    return 0 if ok else 1


def headless() -> int:
    from shuffle.engine import runner

    runner._load_dotenv()
    seed = os.environ.get("SEED_PLAYLIST_ID", "")
    if not seed:
        print("No playlist chosen yet. Run start.py and follow the setup page.")
        return 1
    runner.run(seed, paths.DB)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="start.py", description="Smarter Shuffle.")
    parser.add_argument("command", nargs="?", default="app",
                        choices=("app", "headless", "check", "test-discord", "backfill"),
                        help="app (default): setup page and galaxy in your browser")
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    args, rest = parser.parse_known_args(argv)
    if rest and args.command != "backfill":
        parser.error(f"unrecognized arguments: {' '.join(rest)}")

    os.chdir(paths.ROOT)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    try:
        if args.command == "check":
            return check()
        if args.command == "test-discord":
            return test_discord()
        if args.command == "headless":
            return headless()
        if args.command == "backfill":
            from shuffle.galaxy import backfill

            backfill.main(rest)
            return 0
        from shuffle.web import server

        server.serve(open_browser=not args.no_browser)
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
