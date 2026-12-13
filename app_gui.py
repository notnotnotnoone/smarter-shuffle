"""Clickable launcher for spotify-algo. Double-click the exe, press Start.

Stdlib only (tkinter). Run from source with `python app_gui.py` or build
with `build_exe.bat` to get dist/SpotifyAlgo.exe.
"""

import json
import os
import re
import sys
import threading
import traceback


def base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BASE = base_dir()
# Keep .cache (Spotify token), store.db and galaxy.json next to the exe
# so a double-click launch works from any working directory.
try:
    os.chdir(BASE)
except Exception:
    pass

CONFIG_PATH = os.path.join(BASE, "spotify-algo-config.json")
DB_PATH = os.path.join(BASE, "store.db")

DEFAULTS = {
    "seed_playlist": "",
    "client_id": "",
    "client_secret": "",
    "redirect_uri": "http://127.0.0.1:8888/callback",
    "discord_token": "",
    "discord_channel": "",
    "discord_owner": "",
    "lastfm_key": "",
}

# Optional extras, handed to the engine through the environment.
REMOTE_ENV = {
    "discord_token": "DISCORD_BOT_TOKEN",
    "discord_channel": "DISCORD_CHANNEL_ID",
    "discord_owner": "DISCORD_OWNER_ID",
    "lastfm_key": "LASTFM_API_KEY",
}


def export_env(cfg: dict) -> None:
    for key, name in REMOTE_ENV.items():
        if cfg.get(key):
            os.environ[name] = cfg[key]


def _read_dotenv(path: str) -> dict:
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except Exception:
        pass
    return out


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            saved = json.load(f)
        for k in cfg:
            if saved.get(k):
                cfg[k] = saved[k]
    except Exception:
        pass
    # First-run prefill from .env (ships with defaults, never overwrites saved config).
    if not cfg["client_id"] or not cfg["seed_playlist"] or not all(cfg[k] for k in REMOTE_ENV):
        env = {}
        for p in (os.path.join(BASE, ".env"),
                  os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")):
            env.update(_read_dotenv(p))
        cfg["client_id"] = cfg["client_id"] or env.get("SPOTIFY_CLIENT_ID", "")
        cfg["client_secret"] = cfg["client_secret"] or env.get("SPOTIFY_CLIENT_SECRET", "")
        cfg["redirect_uri"] = cfg["redirect_uri"] or env.get("SPOTIFY_REDIRECT_URI", cfg["redirect_uri"])
        cfg["seed_playlist"] = cfg["seed_playlist"] or env.get("SEED_PLAYLIST_ID", "")
        for key, name in REMOTE_ENV.items():
            cfg[key] = cfg[key] or env.get(name, "")
    # Env vars (CI / power users) win over files.
    cfg["client_id"] = os.environ.get("SPOTIFY_CLIENT_ID", cfg["client_id"])
    cfg["client_secret"] = os.environ.get("SPOTIFY_CLIENT_SECRET", cfg["client_secret"])
    cfg["redirect_uri"] = os.environ.get("SPOTIFY_REDIRECT_URI", cfg["redirect_uri"])
    cfg["seed_playlist"] = os.environ.get("SEED_PLAYLIST_ID", cfg["seed_playlist"])
    for key, name in REMOTE_ENV.items():
        cfg[key] = os.environ.get(name, cfg[key])
    return cfg


def save_config(cfg: dict) -> None:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


def parse_seed(raw: str) -> str:
    raw = (raw or "").strip()
    m = re.search(r"playlist[/:]([A-Za-z0-9]+)", raw)
    return m.group(1) if m else raw


def run_gui() -> None:
    import tkinter as tk
    from tkinter import messagebox, scrolledtext

    cfg = load_config()
    stop_event = None
    worker = None

    root = tk.Tk()
    root.title("Spotify Algo")
    root.geometry("620x720")
    root.minsize(520, 620)

    tk.Label(root, text="Spotify Algo — press Start, keep this window open",
             font=("Segoe UI", 12, "bold")).pack(pady=(12, 4))
    tk.Label(root, text=("1. Play your seed playlist in Spotify   "
                         "2. Press Start   3. First run opens a browser login"),
             font=("Segoe UI", 9), fg="#555").pack(pady=(0, 10))

    form = tk.Frame(root)
    form.pack(fill="x", padx=16)

    entries = {}

    def add_row(label, key, show=None):
        row = tk.Frame(form)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=label, width=14, anchor="w").pack(side="left")
        e = tk.Entry(row, show=show or "")
        e.insert(0, cfg.get(key, ""))
        e.pack(side="left", fill="x", expand=True)
        entries[key] = e

    add_row("Seed playlist", "seed_playlist")
    tk.Label(form, text="Paste the playlist link or ID (e.g. open.spotify.com/playlist/...)",
             font=("Segoe UI", 8), fg="#777").pack(anchor="w")
    add_row("Client ID", "client_id")
    add_row("Client Secret", "client_secret", show="•")
    add_row("Redirect URI", "redirect_uri")
    tk.Label(form, text="Optional: phone remote (Discord bot) and Last.fm for wider finds",
             font=("Segoe UI", 8), fg="#777").pack(anchor="w")
    add_row("Discord token", "discord_token", show="•")
    add_row("Channel ID", "discord_channel")
    add_row("Your user ID", "discord_owner")
    add_row("Last.fm key", "lastfm_key", show="•")

    btnrow = tk.Frame(root)
    btnrow.pack(pady=10)
    start_btn = tk.Button(btnrow, text="▶  Start", font=("Segoe UI", 11, "bold"),
                          bg="#1DB954", fg="white", width=14)
    start_btn.pack(side="left", padx=6)
    stop_btn = tk.Button(btnrow, text="■  Stop", font=("Segoe UI", 11),
                         width=14, state="disabled")
    stop_btn.pack(side="left", padx=6)

    status = tk.Label(root, text="Idle.", font=("Segoe UI", 9), fg="#555")
    status.pack()

    log = scrolledtext.ScrolledText(root, height=16, font=("Consolas", 9))
    log.pack(fill="both", expand=True, padx=16, pady=(6, 16))
    log.configure(state="disabled")

    def append(msg: str):
        def _do():
            log.configure(state="normal")
            log.insert("end", msg.rstrip() + "\n")
            log.see("end")
            log.configure(state="disabled")
        try:
            root.after(0, _do)
        except Exception:
            pass

    def set_status(msg: str, run_state: str):
        def _do():
            status.config(text=msg)
            if run_state == "running":
                start_btn.config(state="disabled")
                stop_btn.config(state="normal")
            elif run_state == "idle":
                start_btn.config(state="normal")
                stop_btn.config(state="disabled")
        try:
            root.after(0, _do)
        except Exception:
            pass

    def do_start():
        nonlocal stop_event, worker
        if worker is not None and worker.is_alive():
            return
        cur = {k: entries[k].get().strip() for k in entries}
        seed = parse_seed(cur["seed_playlist"])
        if not seed:
            messagebox.showwarning("Missing playlist",
                                   "Paste your seed playlist link or ID first.")
            return
        if not cur["client_id"] or not cur["client_secret"]:
            messagebox.showwarning("Missing credentials",
                                   "Enter your Spotify Client ID and Client Secret.\n"
                                   "Get them at developer.spotify.com/dashboard.")
            return
        save_config(cur)
        os.environ["SPOTIFY_CLIENT_ID"] = cur["client_id"]
        os.environ["SPOTIFY_CLIENT_SECRET"] = cur["client_secret"]
        os.environ["SPOTIFY_REDIRECT_URI"] = cur["redirect_uri"] or DEFAULTS["redirect_uri"]
        export_env(cur)

        stop_event = threading.Event()

        def _work():
            try:
                import main as algo_main
                append(f"Starting… seed playlist: {seed}")
                append("First run? A browser tab opens for Spotify login — approve it, then come back here.")
                set_status("Running — play your seed playlist in Spotify.", "running")
                algo_main.run(seed, db_path=DB_PATH, stop_event=stop_event)
                append("Stopped.")
            except SystemExit:
                append("Stopped.")
            except Exception as exc:  # noqa: BLE001 - show it in the GUI
                append(f"ERROR: {exc}")
                try:
                    append(traceback.format_exc(limit=3))
                except Exception:
                    pass
                try:
                    root.after(0, lambda: messagebox.showerror("Spotify Algo error", str(exc)))
                except Exception:
                    pass
            finally:
                set_status("Idle.", "idle")

        worker = threading.Thread(target=_work, daemon=True)
        worker.start()

    def do_stop():
        nonlocal stop_event
        append("Stopping…")
        try:
            if stop_event is not None:
                stop_event.set()
        except Exception:
            pass
        set_status("Stopping…", "idle")
        start_btn.config(state="normal")
        stop_btn.config(state="disabled")

    start_btn.config(command=do_start)
    stop_btn.config(command=do_stop)
    root.protocol("WM_DELETE_WINDOW", lambda: (do_stop(), root.destroy()))
    append("Ready. Paste your playlist, press Start.")
    root.mainloop()


if __name__ == "__main__":
    run_gui()
