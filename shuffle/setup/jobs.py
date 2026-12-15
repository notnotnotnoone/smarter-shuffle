"""The slow setup actions (build the galaxy page, deploy to the cloud), run in the background."""

from __future__ import annotations

import collections
import importlib
import importlib.util
import os
import shutil
import subprocess
import sys
import threading

from shuffle import paths

SECRET_NAME = "spotify-algo-secrets"


def has_modal() -> bool:
    return importlib.util.find_spec("modal") is not None


def modal_signed_in() -> bool:
    if os.environ.get("MODAL_TOKEN_ID"):
        return True
    return os.path.isfile(os.environ.get("MODAL_CONFIG_PATH") or os.path.expanduser("~/.modal.toml"))


def ui_steps() -> list[tuple]:
    npm = shutil.which("npm")
    if not npm:
        raise RuntimeError("Node.js isn't installed. Get it from nodejs.org, then restart Smarter Shuffle.")
    return [("Downloading interface packages", [npm, "install"], paths.FRONTEND),
            ("Building the galaxy", [npm, "run", "build"], paths.FRONTEND)]


def cloud_steps() -> list[tuple]:
    py = [sys.executable, "-m"]
    steps = []
    if not has_modal():
        steps.append(("Installing Modal", py + ["pip", "install", "modal"], paths.ROOT))
    if not modal_signed_in():
        steps.append(("Sign in to Modal in the browser tab that opens", py + ["modal", "setup"], paths.ROOT))
    steps.append(("Saving your keys to Modal",
                  py + ["modal", "secret", "create", SECRET_NAME, "--from-dotenv", paths.ENV, "--force"],
                  paths.ROOT))
    steps.append(("Deploying to Modal", py + ["modal", "deploy", "-m", "shuffle.cloud.modal_app"], paths.ROOT))
    return steps


PLANS = {"ui": ui_steps, "cloud": cloud_steps}


class Job:
    """One background job at a time, with its latest output kept for the page."""

    def __init__(self):
        self._lock = threading.Lock()
        self.kind = None
        self.running = False
        self.ok = None
        self.step = ""
        self.log: collections.deque = collections.deque(maxlen=200)

    def state(self) -> dict:
        return {"kind": self.kind, "running": self.running, "ok": self.ok,
                "step": self.step, "log": list(self.log)}

    def start(self, kind: str) -> None:
        with self._lock:
            if self.running:
                return
            self.kind, self.running, self.ok, self.step = kind, True, None, "Starting"
            self.log.clear()
        threading.Thread(target=self._run, args=(kind,), daemon=True).start()

    def _run(self, kind: str) -> None:
        env = {**os.environ, "PYTHONUTF8": "1"}  # Modal's output breaks cp1252 consoles
        try:
            for label, command, cwd in PLANS[kind]():
                self.step = label
                self.log.append(f"> {label}")
                proc = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        text=True, encoding="utf-8", errors="replace")
                for line in proc.stdout:
                    self.log.append(line.rstrip())
                if proc.wait() != 0:
                    raise RuntimeError(f"{label} failed. The details are below.")
                importlib.invalidate_caches()
            self.ok, self.step = True, "Done"
        except Exception as exc:
            self.ok, self.step = False, str(exc)
        finally:
            self.running = False
