"""`python -m shuffle [command]`. Most people never need this: `start.py` runs it."""

from __future__ import annotations

import argparse
import importlib.util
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
                        choices=("app", "tui", "web", "headless", "check", "test-discord", "backfill"),
                        help="app (default): terminal setup and launch console (use --web for the browser page)")
    parser.add_argument("--web", action="store_true", help="use the browser setup page instead of the terminal UI")
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    args, rest = parser.parse_known_args(argv)
    if rest and args.command != "backfill":
        parser.error(f"unrecognized arguments: {' '.join(rest)}")

    os.chdir(paths.ROOT)
    try:
        if args.command == "check":
            return check()
        if args.command == "test-discord":
            return test_discord()
        if args.command == "backfill":
            from shuffle.galaxy import backfill

            logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
            backfill.main(rest)
            return 0

        want_tui = args.command == "tui" or (args.command == "app" and not args.web)
        interactive = sys.stdin.isatty() and sys.stdout.isatty()
        if want_tui and not interactive:
            want_tui = False  # piped output or a service manager: fall back to the web server
        if want_tui and importlib.util.find_spec("textual") is None:
            print("The terminal UI needs `textual` (pip install -r requirements.txt). "
                  "Opening the browser setup page instead.\n", flush=True)
            want_tui = False
        if want_tui:
            from shuffle.tui.launcher import launch

            return launch(open_browser=not args.no_browser)

        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
        if args.command == "headless":
            return headless()
        from shuffle.web import server

        server.serve(open_browser=not args.no_browser)
        return 0
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
