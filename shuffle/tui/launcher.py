"""Start the local server (if it isn't already running) and open the terminal UI."""

from __future__ import annotations

import contextlib
import io
import logging
import os
import socket
import threading
import time
import warnings

from shuffle import paths
from shuffle.setup import state as setup_state
from shuffle.tui.client import Api, ApiError


def _port_open(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _reachable(api: Api, timeout: float) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            status = api.status()
            if isinstance(status, dict) and "done" in status:
                return True
        except ApiError:
            pass
        time.sleep(0.15)
    return False


def serve_in_thread(engine, port: int):
    """Run the FastAPI app in a daemon thread so the terminal UI owns the main thread."""
    import uvicorn

    from shuffle.web.server import create_app

    config = uvicorn.Config(create_app(engine), host="127.0.0.1", port=port,
                            log_level="critical", access_log=False, log_config=None)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="smarter-shuffle-server", daemon=True)
    thread.start()
    return server, thread


def launch(open_browser: bool = True, port: int | None = None) -> int:
    port = port or setup_state.PORT
    base = f"http://127.0.0.1:{port}"
    api = Api(base)
    server = thread = None

    if _port_open(port):
        if not _reachable(api, timeout=2.0):
            print(f"  Port {port} is being used by another program. Close it and try again.\n")
            return 1
        # Already running: attach as a client of the existing server.
    else:
        os.chdir(paths.ROOT)
        from shuffle.web.server import Engine, _Forward

        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        engine = Engine()
        root_logger.addHandler(_Forward(engine))
        now = setup_state.read_state()
        if now["ready"]:
            threading.Thread(target=engine.rebuild_and_reconnect, daemon=True).start()
        server, thread = serve_in_thread(engine, port)
        if not _reachable(api, timeout=15.0):
            print("  Smarter Shuffle's local server didn't start. Try `python start.py web`.\n")
            server.should_exit = True
            return 1

    from shuffle.tui.app import SetupApp

    app = SetupApp(api, open_browser=open_browser, base_url=base)
    # Stray prints or warnings from libraries would scribble over the terminal UI; swallow them.
    sink = io.StringIO()
    try:
        with warnings.catch_warnings(), contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            warnings.simplefilter("ignore")
            app.run()
    finally:
        if server is not None:
            server.should_exit = True
            if thread is not None:
                thread.join(timeout=5)
    return 0
