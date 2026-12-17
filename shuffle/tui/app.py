"""Smarter Shuffle's terminal UI: a pre-flight checklist that turns into a launch console."""

from __future__ import annotations

import asyncio
import re
import webbrowser

from rich.markup import escape as rich_escape
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, ContentSwitcher, Input, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from .client import Api, ApiError
from .clipboard import read_clipboard, write_clipboard

ORDER = ("keys", "signin", "playlist", "run")
LABELS = {"keys": "Connect Spotify", "signin": "Sign in", "playlist": "Playlist", "run": "Launch"}
PAGES = {"keys": "page-keys", "signin": "page-signin", "playlist": "page-playlist",
         "run": "page-run", "cockpit": "page-cockpit", "extras": "page-extras"}
DASHBOARD_URL = "https://developer.spotify.com/dashboard"
CLIENT_ID_RE = re.compile(r"[A-Za-z0-9]{32}")
LIKED_ID = "__liked__"

HINTS = {
    "keys": "(d) dashboard   (c) copy redirect   (Enter) save   (q) quit",
    "signin": "(Enter) sign in   (1-4) steps   (q) quit",
    "playlist": "(↑↓) choose   (Enter) pick   (Tab) search   (1-4) steps   (q) quit",
    "run": "(Enter) launch   (1-4) steps   (e) extras   (q) quit",
    "cockpit": "(g) galaxy   (e) extras   (1-4) setup steps   (q) quit",
    "extras": "(Esc) back   (Tab) next field   (q) quit",
}

CSS = """
Screen { background: #05060b; color: #e9edf5; }
#rail { height: 3; padding: 1 2 0 2; background: #0d101a; color: #9aa3b7; }
#banner { display: none; height: auto; padding: 0 2; color: #ff8080; }
#banner.visible { display: block; }
#pages { height: 1fr; }
.page { padding: 1 3; height: 1fr; }
.title { color: #ffffff; text-style: bold; height: auto; }
.lead { color: #9aa3b7; height: auto; margin-bottom: 1; }
.section { color: #b39cff; text-style: bold; height: auto; margin-top: 1; }
.note { height: auto; color: #9aa3b7; }
Static.good { color: #7dffb2; }
Static.bad { color: #ff8080; }
.uri { height: auto; padding: 0 1; border: round #2a3044; background: #0d101a; color: #7dffb2; width: 100%; margin-bottom: 1; }
Input { background: #141826; border: tall #2a3044; color: #e9edf5; margin-bottom: 1; }
Input:focus { border: tall #7dffb2; }
Button { border: round #2a3044; background: #141826; color: #e9edf5; height: 3; min-width: 6; margin-right: 1; margin-bottom: 1; }
Button:hover { border: round #7dffb2; }
Button.primary { background: #7dffb2; color: #04140b; border: round #7dffb2; text-style: bold; }
Button.primary:hover { background: #a5ffcb; }
Button.ghost { background: #0d101a; color: #e9edf5; }
Button.selected { border: heavy #7dffb2; color: #7dffb2; background: #101c18; }
Button:disabled { color: #5b647a; border: round #1f2433; background: #0d101a; }
.row { height: auto; }
.row Input { width: 1fr; }
.row Button { width: auto; }
#playlist-list { height: 1fr; max-height: 11; margin-bottom: 1; border: round #2a3044; background: #0d101a; }
#playlist-list:focus { border: round #7dffb2; }
#job-log, #extras-job-log { height: 6; border: round #1f2433; background: #0d101a; color: #9aa3b7; margin-bottom: 1; }
#cockpit-log { height: 1fr; min-height: 4; border: round #1f2433; background: #0d101a; color: #9aa3b7; padding: 0 1; margin-bottom: 1; }
#hints { height: 1; padding: 0 2; background: #0d101a; color: #6f7891; }
"""


class SetupApp(App):
    """Pre-flight setup + launch console, driven by the local server's setup API."""

    TITLE = "Smarter Shuffle"
    BINDINGS = [
        Binding("1", "goto('keys')", "Connect", show=False),
        Binding("2", "goto('signin')", "Sign in", show=False),
        Binding("3", "goto('playlist')", "Playlist", show=False),
        Binding("4", "goto('run')", "Launch", show=False),
        Binding("d", "dashboard", "Dashboard", show=False),
        Binding("c", "copy_redirect", "Copy redirect", show=False),
        Binding("e", "extras", "Extras", show=False),
        Binding("g", "galaxy", "Galaxy", show=False),
        Binding("l", "launch_console", "Launch console", show=False),
        Binding("escape", "back", "Back", show=False),
        Binding("ctrl+q", "quit", "Quit", show=False, priority=True),
        Binding("q", "quit", "Quit", show=False),
    ]
    CSS = CSS

    def __init__(self, api: Api, *, open_browser: bool = True,
                 base_url: str = "http://127.0.0.1:27182"):
        super().__init__()
        self.api = api
        self.open_browser = open_browser
        self.base_url = base_url.rstrip("/")
        self.status: dict | None = None
        self.page = "keys"
        self._prev_page = "run"
        self._playlists: list | None = None
        self._playlists_loaded = False
        self._playlists_loading = False
        self._playlist_busy = False
        self._playlist_filter = ""
        self._signin_awaiting = False
        self._signin_custom = False
        self._signin_busy = False
        self._signin_url = ""
        self._keys_busy = False
        self._finish_busy = False
        self._mode_busy = False
        self._job_watch: dict | None = None
        self._job_state: dict | None = None
        self._job_log_seen: tuple | None = None
        self._job_running = False
        self._tick_busy = False
        self._ticks = 0
        self._clip_last: str | None = None
        self._clipboard_autofill = False
        self._auto_copied = False
        self._auto_opened_galaxy = False
        self._engine: dict | None = None
        self._engine_logs_seen: tuple | None = None
        self._engine_start_attempted = False
        self._picked_seen: str | None = None
        self._quit_hint_shown = False
        self._booted = False

    # ------------------------------------------------------------------ layout

    def compose(self) -> ComposeResult:
        yield Static("", id="rail", markup=True)
        yield Static("", id="banner", markup=False)
        with ContentSwitcher(initial="page-keys", id="pages"):
            with VerticalScroll(id="page-keys", classes="page"):
                yield Static("Connect your Spotify", classes="title")
                yield Static(
                    "Spotify asks every app to bring its own free developer app. You only do this "
                    "once — sign in to the developer dashboard with a Premium account. The free "
                    "Personal tier is enough.", classes="lead")
                yield Static("1  Create the app", classes="section")
                yield Static(
                    "Press Create app. Any name and description work.\n"
                    "Paste the Redirect URI below into Redirect URIs — use 127.0.0.1 exactly "
                    "(Spotify rejects localhost). Press Add, tick Web API, then Save.",
                    classes="lead")
                yield Static("", id="redirect-uri", classes="uri", markup=False)
                with Horizontal(classes="row"):
                    yield Button("Open dashboard  (d)", id="open-dashboard", classes="ghost")
                    yield Button("Copy redirect URI  (c)", id="copy-redirect", classes="ghost")
                yield Static("2  Copy the Client ID from the app's Settings (View client ID)",
                             classes="section")
                yield Input(placeholder="Paste your 32-character Client ID", id="client-id")
                with Horizontal(classes="row"):
                    yield Button("Older app with a client secret?", id="toggle-secret", classes="ghost")
                yield Input(placeholder="Client secret (optional, older apps only)",
                            password=True, id="client-secret")
                yield Button("Save Client ID", id="save-keys", classes="primary")
                yield Static("", id="keys-note", classes="note", markup=False)

            with VerticalScroll(id="page-signin", classes="page"):
                yield Static("Sign in to Spotify", classes="title")
                yield Static(
                    "Spotify will ask you to allow your app to see what's playing, add songs to "
                    "your queue and read your library.", classes="lead")
                yield Static("", id="signed-in", classes="note good", markup=False)
                yield Button("Sign in with Spotify", id="signin-button", classes="primary")
                yield Static("", id="signin-note", classes="note", markup=False)
                yield Static("", id="signin-url", classes="uri", markup=False)
                with Horizontal(classes="row"):
                    yield Input(placeholder="Browser didn't come back? Paste the address-bar link here",
                                id="callback-url")
                    yield Button("Finish from link", id="callback-go", classes="ghost")
                yield Static(
                    "Saw INVALID_CLIENT: Invalid redirect URI? The address in your Spotify app must "
                    "be exactly the Redirect URI from step 1 (127.0.0.1, with :27182/callback), "
                    "and you have to press Save.", classes="note", markup=False)
                yield Button("Continue", id="signin-continue", classes="primary")

            with VerticalScroll(id="page-playlist", classes="page"):
                yield Static("Pick your seed playlist", classes="title")
                yield Static(
                    "Choose one that sounds like you. While you play it, Smarter Shuffle chooses "
                    "what comes next.", classes="lead")
                yield Input(placeholder="Search your playlists", id="playlist-filter")
                yield OptionList(id="playlist-list")
                yield Static("", id="playlist-note", classes="note", markup=False)
                with Horizontal(classes="row"):
                    yield Input(placeholder="Or paste a playlist link / Spotify URI",
                                id="playlist-link")
                    yield Button("Use link", id="playlist-link-go", classes="ghost")

            with VerticalScroll(id="page-run", classes="page"):
                yield Static("Where should it run?", classes="title")
                yield Static(
                    "You can change this later. Extras (Discord remote, Last.fm, the 3D galaxy) "
                    "are optional — press (e) any time.", classes="lead")
                with Horizontal(classes="row"):
                    yield Button("On this computer", id="mode-local", classes="mode")
                    yield Button("In the cloud (Modal)", id="mode-modal", classes="mode")
                yield Static("", id="mode-note", classes="note", markup=False)
                yield Button("Deploy to the cloud", id="deploy-cloud", classes="primary")
                yield Static("", id="job-step", classes="note", markup=False)
                yield RichLog(id="job-log", max_lines=120, wrap=True)
                yield Button("Start listening", id="finish", classes="primary")
                yield Static("", id="finish-note", classes="note", markup=False)

            with VerticalScroll(id="page-cockpit", classes="page"):
                yield Static("Launch console", classes="title")
                yield Static("", id="cockpit-status", classes="lead", markup=True)
                yield Static("", id="cockpit-playing", classes="note", markup=True)
                yield Static("", id="cockpit-pick", classes="note", markup=True)
                yield RichLog(id="cockpit-log", max_lines=80, wrap=True)
                with Horizontal(classes="row"):
                    yield Button("Start listening", id="cockpit-start", classes="primary")
                    yield Button("Open the 3D galaxy  (g)", id="open-galaxy", classes="ghost")
                    yield Button("Extras  (e)", id="cockpit-extras", classes="ghost")

            with VerticalScroll(id="page-extras", classes="page"):
                yield Static("Extras — optional", classes="title")
                yield Static("Nothing here is needed to start listening.", classes="lead")
                yield Static("3D Song Galaxy", classes="section")
                yield Static("", id="galaxy-status", classes="note", markup=False)
                yield Button("Build the 3D galaxy", id="build-galaxy", classes="ghost")
                yield Static("Discord phone remote", classes="section")
                yield Static("", id="discord-flag", classes="note good", markup=False)
                yield Static(
                    "discord.com/developers: New Application, Bot, Reset Token. OAuth2 → URL "
                    "Generator: scopes bot + applications.commands, permissions View Channels + "
                    "Send Messages; open its link to invite it. In Discord: Settings, Advanced, "
                    "Developer Mode, then right-click your channel and your name to Copy ID.",
                    classes="lead")
                yield Input(placeholder="Bot token", password=True, id="discord-token")
                yield Input(placeholder="Channel ID (digits)", id="discord-channel")
                yield Input(placeholder="Your user ID (digits)", id="discord-owner")
                yield Button("Send a test message", id="discord-save", classes="ghost")
                yield Static("", id="discord-note", classes="note", markup=False)
                yield Static("Last.fm", classes="section")
                yield Static("", id="lastfm-flag", classes="note good", markup=False)
                yield Input(placeholder="Last.fm API key", password=True, id="lastfm-key")
                yield Button("Save Last.fm key", id="lastfm-save", classes="ghost")
                yield Static("", id="lastfm-note", classes="note", markup=False)
                yield Static("", id="extras-job-step", classes="note", markup=False)
                yield RichLog(id="extras-job-log", max_lines=120, wrap=True)
                yield Button("Back  (Esc)", id="extras-back", classes="ghost")

        yield Static("", id="hints", markup=False)

    # ------------------------------------------------------------------ lifecycle

    async def on_mount(self) -> None:
        self.query_one("#client-secret", Input).display = False
        self.query_one("#signin-url", Static).display = False
        self.query_one("#signin-continue", Button).display = False
        self.query_one("#deploy-cloud", Button).display = False
        self.query_one("#job-step", Static).display = False
        self.query_one("#job-log", RichLog).display = False
        self.query_one("#cockpit-start", Button).display = False
        self.query_one("#extras-job-step", Static).display = False
        self.query_one("#extras-job-log", RichLog).display = False
        self.query_one("#banner", Static).display = False
        try:
            self.status = await asyncio.to_thread(self.api.status)
        except ApiError as exc:
            self._show_offline(str(exc))
        if self.status:
            self._apply_status()
            if self.status.get("ready"):
                self.show_page("cockpit")
                if self.status.get("ui_built") and self.open_browser:
                    self.set_timer(0.8, self._auto_open_galaxy)
            else:
                self.show_page(self.first_unfinished())
        self._booted = True
        self.set_interval(0.8, self._tick)

    def _auto_open_galaxy(self) -> None:
        if self._auto_opened_galaxy:
            return
        self._auto_opened_galaxy = True
        try:
            webbrowser.open(self.base_url + "/")
            self.notify("Opened the 3D galaxy in your browser.", timeout=4)
        except Exception:
            pass

    # ------------------------------------------------------------------ helpers

    def first_unfinished(self) -> str:
        done = (self.status or {}).get("done", {})
        for step in ORDER:
            if step != "run" and not done.get(step):
                return step
        return "run"

    def reachable(self, step: str) -> bool:
        if not self.status:
            return step == "keys"
        done = self.status.get("done", {})
        index = ORDER.index(step)
        return all(done.get(prior) for prior in ORDER[:index])

    def _show_offline(self, message: str) -> None:
        banner = self.query_one("#banner", Static)
        banner.update(f"Smarter Shuffle isn't answering ({message}) Double-click Start.bat again, then this picks up.")
        banner.display = True

    def _clear_offline(self) -> None:
        self.query_one("#banner", Static).display = False

    def _note(self, selector: str, message: str = "", kind: str = "") -> None:
        el = self.query_one(selector, Static)
        el.update(message or "")
        el.set_class(kind == "good", "good")
        el.set_class(kind == "bad", "bad")

    def _copy(self, text: str) -> bool:
        ok = False
        try:
            ok = write_clipboard(text) or ok
        except Exception:
            pass
        try:
            self.copy_to_clipboard(text)  # OSC 52 for terminals that support it
            ok = True
        except Exception:
            pass
        return ok

    def _render_rail(self) -> None:
        done = (self.status or {}).get("done", {})
        parts = []
        for i, step in enumerate(ORDER, 1):
            label = LABELS[step]
            if done.get(step):
                parts.append(f"[#7dffb2]●[/] {i} {label}")
            elif self.page == step:
                parts.append(f"[bold #ffffff]◉ {i} {label}[/]")
            else:
                parts.append(f"[#6f7891]○ {i} {label}[/]")
        self.query_one("#rail", Static).update(
            "[bold #ffffff]SMARTER SHUFFLE[/]  [#4b5368]│[/]  " + "   ".join(parts))

    def _render_hints(self) -> None:
        self.query_one("#hints", Static).update(HINTS.get(self.page, ""))

    def _apply_status(self) -> None:
        """Refresh everything that is derived from setup status without touching notes."""
        if not self.status:
            return
        self._render_rail()
        # keys
        uri = self.status.get("redirect_uri", "")
        self.query_one("#redirect-uri", Static).update(uri)
        cid_input = self.query_one("#client-id", Input)
        if not cid_input.value and self.status.get("client_id"):
            cid_input.value = self.status["client_id"]
        self.query_one("#client-secret", Input).placeholder = (
            "Saved — paste again only to change it" if self.status.get("has_secret")
            else "Client secret (optional, older apps only)")
        save_btn = self.query_one("#save-keys", Button)
        save_btn.label = "Save Client ID" if not self.status.get("done", {}).get("keys") else "Save Client ID again"
        # signin
        signed_in = bool(self.status.get("done", {}).get("signin"))
        self.query_one("#signed-in", Static).update("You're signed in ✓" if signed_in else "")
        self.query_one("#signin-button", Button).label = (
            "Sign in again" if signed_in else "Sign in with Spotify")
        self.query_one("#signin-continue", Button).display = signed_in
        # run
        self._render_run()
        # extras
        self._render_extras()
        # playlist current
        self._render_playlist_current()

    def _render_run(self) -> None:
        if not self.status:
            return
        runtime = self.status.get("runtime", "local")
        local_btn = self.query_one("#mode-local", Button)
        modal_btn = self.query_one("#mode-modal", Button)
        local_btn.set_class(runtime == "local", "selected")
        modal_btn.set_class(runtime == "modal", "selected")
        cloud = runtime == "modal"
        local_btn.label = "● On this computer" if runtime == "local" else "On this computer"
        modal_btn.label = "● In the cloud (Modal)" if cloud else "In the cloud (Modal)"
        note = self.query_one("#mode-note", Static)
        if cloud:
            note.update("Deploying installs Modal if needed, opens a sign-in tab the first time, "
                        "copies your keys to your Modal account and starts it there.")
        else:
            note.update("Free. Keep this window open while you listen; your phone or car can still "
                        "control playback through Spotify.")
        self.query_one("#deploy-cloud", Button).display = cloud
        self.query_one("#finish", Button).display = not cloud
        self._render_job()

    def _render_playlist_current(self) -> None:
        if not self.status:
            return
        playlist = self.status.get("playlist")
        if playlist and self.status.get("done", {}).get("playlist"):
            self.query_one("#playlist-link", Input).placeholder = (
                f"Current seed: {playlist.get('name', 'playlist')} — paste a link to change it")

    def _render_extras(self) -> None:
        if not self.status:
            return
        built = bool(self.status.get("ui_built"))
        node = bool(self.status.get("node"))
        status_el = self.query_one("#galaxy-status", Static)
        build_btn = self.query_one("#build-galaxy", Button)
        if built:
            status_el.update("The 3D galaxy is built ✓ — press (g) to open it in your browser.")
            build_btn.display = False
        elif not node:
            status_el.update("The 3D galaxy needs Node.js (nodejs.org). Install it and restart, or "
                             "skip it: listening works without the galaxy.")
            build_btn.display = False
        else:
            status_el.update("The 3D galaxy is a one-time build of about a minute. Listening works "
                             "without it.")
            build_btn.display = True
            build_btn.disabled = self._job_running
        self.query_one("#discord-flag", Static).update(
            "● on — your phone remote is connected." if self.status.get("discord") else
            "(optional) Free phone controls through a Discord bot.")
        self.query_one("#lastfm-flag", Static).update(
            "● on — saved." if self.status.get("lastfm") else
            "(optional) Helps find songs further from your usual taste.")

    def _render_job(self) -> None:
        job = self._job_state or {}
        running = bool(job.get("running"))
        has_job = bool(job.get("kind"))
        self._job_running = running
        step_el = self.query_one("#job-step", Static)
        log_el = self.query_one("#job-log", RichLog)
        step_el.display = has_job
        log_el.display = has_job
        extras_step = self.query_one("#extras-job-step", Static)
        extras_log = self.query_one("#extras-job-log", RichLog)
        extras_step.display = has_job
        extras_log.display = has_job
        if not has_job:
            return
        kind = job.get("kind")
        if running:
            text = f"{job.get('step', 'Working')}…"
            kind_note = ""
        elif job.get("ok"):
            text = "Deployed to the cloud." if kind == "cloud" else "The 3D galaxy is built."
            kind_note = "good"
        else:
            text = job.get("step") or "That didn't finish."
            kind_note = "bad"
        for el in (step_el, extras_step):
            el.update(text)
            el.set_class(kind_note == "good", "good")
            el.set_class(kind_note == "bad", "bad")
        log = tuple(job.get("log") or ())
        if log != self._job_log_seen:
            self._job_log_seen = log
            for widget in (log_el, extras_log):
                widget.clear()
                for line in log[-100:]:
                    widget.write(line)
        buttons = [self.query_one("#build-galaxy", Button), self.query_one("#deploy-cloud", Button)]
        for button in buttons:
            button.disabled = running
        self._render_extras()

    # ------------------------------------------------------------------ navigation

    def show_page(self, page: str) -> None:
        if page in ORDER and not self.reachable(page):
            target = self.first_unfinished()
            self.notify(f"Finish step {ORDER.index(target) + 1} ({LABELS[target]}) first.", severity="warning", timeout=3)
            page = target
        if self.page != "extras" and page != self.page:
            self._prev_page = self.page
        self.page = page
        self.query_one("#pages", ContentSwitcher).current = PAGES[page]
        self._render_rail()
        self._render_hints()
        if page == "keys":
            if not self.status or not self.status.get("done", {}).get("keys"):
                self.query_one("#client-id", Input).focus()
                self._maybe_auto_copy_redirect()
        elif page == "signin":
            self.query_one("#signin-button", Button).focus()
        elif page == "playlist":
            self._render_playlist_current()
            asyncio.create_task(self._load_playlists())
            self.query_one("#playlist-filter", Input).focus()
        elif page == "run":
            self._render_run()
            if self.status and self.status.get("runtime") == "modal":
                self.query_one("#deploy-cloud", Button).focus()
            else:
                self.query_one("#finish", Button).focus()
        elif page == "cockpit":
            self.query_one("#cockpit-status", Static).update("Checking the engine…")
            asyncio.create_task(self._poll_engine())
        elif page == "extras":
            self._render_extras()
            self._render_job()
            self.query_one("#extras-back", Button).focus()

    def _maybe_auto_copy_redirect(self) -> None:
        if self._auto_copied or not self.status or self.status.get("done", {}).get("keys"):
            return
        self._auto_copied = True
        uri = self.status.get("redirect_uri", "")
        if uri and self._copy(uri):
            self.query_one("#copy-redirect", Button).label = "Copied ✓"
            self.notify("Redirect URI copied to your clipboard.", timeout=3)

    async def action_goto(self, step: str) -> None:
        if not self.status:
            return
        if step in ORDER:
            self.show_page(step)

    async def action_dashboard(self) -> None:
        try:
            opened = webbrowser.open(DASHBOARD_URL)
        except Exception:
            opened = False
        if not opened:
            self.notify(f"Open this in a browser: {DASHBOARD_URL}", timeout=8)
        else:
            self.notify("Opened the Spotify developer dashboard.", timeout=3)

    async def action_copy_redirect(self) -> None:
        if not self.status:
            return
        uri = self.status.get("redirect_uri", "")
        if self._copy(uri):
            button = self.query_one("#copy-redirect", Button)
            button.label = "Copied ✓"

            def reset_label() -> None:
                button.label = "Copy redirect URI  (c)"

            self.set_timer(1.5, reset_label)
            self.notify("Redirect URI copied to your clipboard.", timeout=3)
        else:
            self.notify(f"Couldn't copy automatically — the URI is: {uri}", timeout=8)

    async def action_extras(self) -> None:
        if self.page != "extras":
            self.show_page("extras")

    async def action_launch_console(self) -> None:
        if self.status and self.status.get("ready"):
            self.show_page("cockpit")
        else:
            self.notify("Finish the setup steps first.", severity="warning", timeout=3)

    async def action_galaxy(self) -> None:
        self._open_galaxy()

    def _open_galaxy(self) -> None:
        if not self.status or not self.status.get("ui_built"):
            self.notify("The 3D galaxy isn't built yet — press (e) to build it. Listening works without it.",
                        timeout=6)
            return
        if not self.open_browser:
            self.notify(f"Open the galaxy in a browser: {self.base_url}/", timeout=8)
            return
        try:
            webbrowser.open(self.base_url + "/")
            self.notify("Opened the 3D galaxy in your browser.", timeout=4)
        except Exception:
            self.notify(f"Couldn't open a browser — go to {self.base_url}/", timeout=8)

    async def action_back(self) -> None:
        if self.page == "extras":
            target = self._prev_page
            if not self.status or not self.status.get("ready"):
                target = self.first_unfinished() if target == "cockpit" else target
            self.show_page(target)
        elif self.page in ORDER and self.status and self.status.get("ready"):
            self.show_page(self.first_unfinished())

    async def action_quit(self) -> None:
        local_running = (self.status or {}).get("runtime") == "local" and self.status.get("ready") \
            and (self._engine or {}).get("engine_state") == "running"
        if local_running and not self._quit_hint_shown:
            self._quit_hint_shown = True
            self.notify("Quitting stops local listening. Press (q) again to quit.", severity="warning", timeout=5)
            return
        self.exit()

    # ------------------------------------------------------------------ events

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "open-dashboard":
            await self.action_dashboard()
        elif bid == "copy-redirect":
            await self.action_copy_redirect()
        elif bid == "toggle-secret":
            await self._toggle_secret()
        elif bid == "save-keys":
            await self._save_keys()
        elif bid == "signin-button":
            await self._start_signin()
        elif bid == "callback-go":
            await self._finish_from_paste()
        elif bid == "signin-continue":
            self.show_page(self.first_unfinished())
        elif bid == "playlist-link-go":
            await self._use_playlist_link()
        elif bid in ("mode-local", "mode-modal"):
            await self._switch_mode("local" if bid == "mode-local" else "modal")
        elif bid == "deploy-cloud":
            await self._start_job("cloud", auto_finish=True)
        elif bid == "build-galaxy":
            await self._start_job("ui", auto_finish=False)
        elif bid == "finish":
            await self._finish_setup()
        elif bid == "cockpit-start":
            await self._start_engine_clicked()
        elif bid == "open-galaxy":
            self._open_galaxy()
        elif bid == "cockpit-extras":
            self.show_page("extras")
        elif bid == "extras-back":
            await self.action_back()
        elif bid == "discord-save":
            await self._save_discord()
        elif bid == "lastfm-save":
            await self._save_lastfm()

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        iid = event.input.id
        if iid in ("client-id", "client-secret"):
            await self._save_keys()
        elif iid == "callback-url":
            await self._finish_from_paste()
        elif iid == "playlist-link":
            await self._use_playlist_link()
        elif iid == "playlist-filter":
            self.query_one("#playlist-list", OptionList).focus()
        elif iid in ("discord-token", "discord-channel", "discord-owner"):
            await self._save_discord()
        elif iid == "lastfm-key":
            await self._save_lastfm()

    async def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "playlist-filter":
            self._playlist_filter = event.value
            self._draw_playlists()
        elif event.input.id == "client-id":
            if event.value.strip() != (self._clip_last or "").strip():
                self._clipboard_autofill = False

    async def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id == "playlist-list" and event.option.id:
            await self._pick_playlist(str(event.option.id))

    # ------------------------------------------------------------------ keys step

    async def _toggle_secret(self) -> None:
        secret = self.query_one("#client-secret", Input)
        secret.display = not secret.display
        if secret.display:
            secret.focus()

    async def _save_keys(self) -> None:
        if self._keys_busy:
            return
        cid_input = self.query_one("#client-id", Input)
        secret_input = self.query_one("#client-secret", Input)
        cid = cid_input.value.strip()
        secret = secret_input.value.strip() if secret_input.display else ""
        if not cid:
            self._note("#keys-note", "Paste your Spotify Client ID first.", "bad")
            cid_input.focus()
            return
        self._keys_busy = True
        self._note("#keys-note", "Checking with Spotify…" if secret else "Saving…")
        try:
            res = await asyncio.to_thread(self.api.keys, cid, secret)
        except ApiError as exc:
            self._note("#keys-note", str(exc), "bad")
            return
        finally:
            self._keys_busy = False
        if not res.get("ok"):
            message = res.get("message") or "Spotify didn't accept that Client ID."
            self._note("#keys-note", message, "bad")
            self.notify("That Client ID didn't work.", severity="error", timeout=4)
            cid_input.focus()
            return
        secret_input.value = ""
        secret_input.display = False
        try:
            self.status = await asyncio.to_thread(self.api.status)
        except ApiError:
            pass
        self._apply_status()
        self._note("#keys-note", res.get("message") or "Saved.", "good")
        self.notify("Spotify app connected ✓", timeout=3)
        if self.status and self.status.get("done", {}).get("keys"):
            self.show_page(self.first_unfinished())

    # ------------------------------------------------------------------ signin step

    async def _start_signin(self) -> None:
        if self._signin_busy:
            return
        self._signin_busy = True
        self._signin_custom = False
        self._set_signin_url("")
        self._note("#signin-note", "Opening Spotify…")
        try:
            res = await asyncio.to_thread(self.api.signin, "tui")
        except ApiError as exc:
            self._note("#signin-note", str(exc), "bad")
            self._signin_busy = False
            return
        self._signin_busy = False
        if not res.get("ok"):
            self._note("#signin-note", res.get("message") or "Couldn't start sign-in.", "bad")
            return
        url = res.get("url")
        if url:
            self._signin_url = url
            self._set_signin_url(url)
            opened = False
            if self.open_browser:
                try:
                    opened = await asyncio.to_thread(webbrowser.open, url)
                except Exception:
                    opened = False
            self._copy(url)
            if opened:
                hint = "Approve access in the Spotify tab that just opened."
            elif self.open_browser:
                hint = ("Couldn't open a browser automatically — open the sign-in link below in any "
                        "browser (it's copied to your clipboard).")
            else:
                hint = "Open the sign-in link below in a browser (it's copied to your clipboard)."
            self._note("#signin-note", f"{hint} Waiting…")
        else:
            self._signin_custom = True
            self._note("#signin-note",
                       (res.get("message") or "Approve access in the Spotify tab that just opened.") + " Waiting…")
        self._signin_awaiting = True

    def _set_signin_url(self, url: str) -> None:
        el = self.query_one("#signin-url", Static)
        el.update(url)
        el.display = bool(url)

    async def _finish_from_paste(self) -> None:
        inp = self.query_one("#callback-url", Input)
        url = inp.value.strip()
        if not url:
            self._note("#signin-note", "Paste the full link from your browser's address bar first.", "bad")
            return
        self._note("#signin-note", "Finishing sign-in from that link…")
        try:
            st = await asyncio.to_thread(self.api.complete_callback, url)
        except ApiError as exc:
            self._note("#signin-note", str(exc), "bad")
            return
        self.status = st
        self._apply_status()
        if st.get("done", {}).get("signin"):
            inp.value = ""
            self._signin_awaiting = False
            self._set_signin_url("")
            self._note("#signin-note", "")
            self.notify("Signed in to Spotify ✓", timeout=3)
            self.show_page(self.first_unfinished())
        elif st.get("signin_error"):
            self._note("#signin-note", st["signin_error"], "bad")
        else:
            self._note("#signin-note", "That link didn't finish sign-in. Press Sign in again to get a new one.", "bad")

    def _signin_succeeded(self) -> None:
        self._signin_awaiting = False
        self._set_signin_url("")
        self._note("#signin-note", "")
        self._apply_status()
        self.notify("Signed in to Spotify ✓", timeout=3)
        self.show_page(self.first_unfinished())

    # ------------------------------------------------------------------ playlist step

    async def _load_playlists(self) -> None:
        if self._playlists_loaded:
            self._draw_playlists()
            return
        if self._playlists_loading:
            return
        self._playlists_loading = True
        self._note("#playlist-note", "Loading your playlists…")
        try:
            res = await asyncio.to_thread(self.api.playlists)
        except ApiError as exc:
            self._playlists_loading = False
            self._note("#playlist-note", str(exc), "bad")
            self._show_liked_only()
            return
        self._playlists_loading = False
        if not res.get("ok"):
            self._note("#playlist-note", res.get("message") or "Couldn't load your playlists.", "bad")
            self._show_liked_only()
            return
        self._playlists = res.get("items") or []
        self._playlists_loaded = True
        self._draw_playlists()

    def _show_liked_only(self) -> None:
        """Loading the playlist grid failed; at least keep the Liked Songs shortcut clickable."""
        if self._playlist_filter.strip():
            return
        listing = self.query_one("#playlist-list", OptionList)
        listing.clear_options()
        listing.add_options([Option("★ Build a seed from Liked Songs — creates a private playlist for you",
                                    id=LIKED_ID)])
        try:
            listing.highlighted = 0
        except Exception:
            pass

    def _draw_playlists(self, keep_note: bool = False) -> None:
        wanted = self._playlist_filter.strip().lower()
        options: list[Option] = []
        if not wanted or wanted in "build a seed from liked songs":
            options.append(Option("★ Build a seed from Liked Songs — creates a private playlist for you",
                                  id=LIKED_ID))
        for p in self._playlists or []:
            name = str(p.get("name", "Untitled"))
            if wanted and wanted not in name.lower():
                continue
            count = p.get("count")
            suffix = f"  ·  {count} songs" if count is not None else ""
            options.append(Option(f"{rich_escape(name)}{suffix}", id=str(p.get("id"))))
        listing = self.query_one("#playlist-list", OptionList)
        listing.clear_options()
        listing.add_options(options)
        if options:
            try:
                listing.highlighted = 0
            except Exception:
                pass
        if keep_note:
            return
        if self._playlists_loaded and not self._playlists and not wanted:
            self._note("#playlist-note", "No playlists found. Paste a link below, or build a seed from Liked Songs.")
        elif self._playlists_loaded and not options:
            self._note("#playlist-note", "No playlist with that name.")
        elif not self._playlists_loaded and not options:
            self._note("#playlist-note", "No playlist with that name.")
        else:
            self._note("#playlist-note", "")

    async def _pick_playlist(self, pid: str) -> None:
        if self._playlist_busy:
            return
        self._playlist_busy = True
        try:
            if pid == LIKED_ID:
                self._note("#playlist-note", "Building a seed playlist from your Liked Songs…")
                try:
                    res = await asyncio.to_thread(self.api.seed_liked)
                except ApiError as exc:
                    self._note("#playlist-note", str(exc), "bad")
                    return
            else:
                self._note("#playlist-note", "Saving…")
                try:
                    res = await asyncio.to_thread(self.api.playlist, pid)
                except ApiError as exc:
                    self._note("#playlist-note", str(exc), "bad")
                    return
            if not res.get("ok"):
                self._note("#playlist-note", res.get("message") or "Couldn't save that playlist.", "bad")
                return
            try:
                self.status = await asyncio.to_thread(self.api.status)
            except ApiError:
                pass
            self._apply_status()
            self._note("#playlist-note", res.get("message") or "Playlist saved.", "good")
            self.notify(res.get("message") or "Playlist saved.", timeout=4)
            if self.status and self.status.get("done", {}).get("playlist"):
                self.show_page("run")
        finally:
            self._playlist_busy = False

    async def _use_playlist_link(self) -> None:
        inp = self.query_one("#playlist-link", Input)
        value = inp.value.strip()
        if not value:
            self._note("#playlist-note", "Paste a playlist link or Spotify URI first.", "bad")
            return
        if self._playlist_busy:
            return
        self._playlist_busy = True
        self._note("#playlist-note", "Saving…")
        try:
            res = await asyncio.to_thread(self.api.playlist, value)
        except ApiError as exc:
            self._note("#playlist-note", str(exc), "bad")
            return
        finally:
            self._playlist_busy = False
        if not res.get("ok"):
            self._note("#playlist-note", res.get("message") or "Couldn't save that playlist.", "bad")
            return
        inp.value = ""
        try:
            self.status = await asyncio.to_thread(self.api.status)
        except ApiError:
            pass
        self._apply_status()
        self._note("#playlist-note", res.get("message") or "Playlist saved.", "good")
        self.show_page("run")

    # ------------------------------------------------------------------ run step

    async def _switch_mode(self, mode: str) -> None:
        if self._mode_busy or not self.status:
            return
        if self._job_running:
            self.notify("Wait for the current task to finish before switching.", timeout=3)
            return
        if self.status.get("runtime") == mode:
            return
        self._mode_busy = True
        try:
            try:
                res = await asyncio.to_thread(self.api.runtime, mode)
            except ApiError as exc:
                self._note("#mode-note", str(exc), "bad")
                return
            if not res.get("ok"):
                self._note("#mode-note", res.get("message") or "Couldn't change where it runs.", "bad")
                return
            self.status = await asyncio.to_thread(self.api.status)
        except ApiError:
            pass
        finally:
            self._mode_busy = False
        self._apply_status()
        self.query_one("#deploy-cloud" if mode == "modal" else "#finish", Button).focus()

    async def _start_job(self, kind: str, auto_finish: bool) -> None:
        if self._job_running:
            return
        self._job_watch = {"kind": kind, "auto_finish": auto_finish}
        self._job_log_seen = None
        try:
            job = await asyncio.to_thread(self.api.start_job, kind)
        except ApiError as exc:
            self._job_watch = None
            self._note("#job-step" if kind == "cloud" else "#extras-job-step", str(exc), "bad")
            return
        self._job_state = job
        if not job.get("running") and not job.get("kind"):
            self._job_watch = None
        self._render_job()

    async def _poll_job(self) -> None:
        try:
            job = await asyncio.to_thread(self.api.job)
        except ApiError:
            return
        self._job_state = job
        self._render_job()
        watch = self._job_watch
        if watch and not job.get("running"):
            kind = job.get("kind")
            if kind == watch.get("kind"):
                self._job_watch = None
                if not job.get("ok"):
                    self.notify(job.get("step") or "That job didn't finish.", severity="error", timeout=5)
                elif watch.get("auto_finish"):
                    await self._finish_setup(source="cloud")

    async def _finish_setup(self, source: str = "button") -> None:
        if self._finish_busy:
            return
        self._finish_busy = True
        self._note("#finish-note", "Starting…")
        try:
            res = await asyncio.to_thread(self.api.finish)
        except ApiError as exc:
            self._note("#finish-note", str(exc), "bad")
            self._finish_busy = False
            return
        self._finish_busy = False
        if not res.get("ok"):
            message = res.get("message") or "Finish the steps above first."
            self._note("#finish-note", message, "bad")
            if source == "cloud":
                self.notify(message, severity="error", timeout=5)
            return
        try:
            self.status = await asyncio.to_thread(self.api.status)
        except ApiError:
            pass
        self._note("#finish-note", "")
        self._apply_status()
        self.show_page("cockpit")

    # ------------------------------------------------------------------ cockpit

    async def _start_engine_clicked(self) -> None:
        try:
            self._engine = await asyncio.to_thread(self.api.engine_start)
        except ApiError as exc:
            self.notify(str(exc), severity="error", timeout=4)
            return
        await self._poll_engine()

    async def _poll_engine(self) -> None:
        try:
            state = await asyncio.to_thread(self.api.engine)
        except ApiError:
            return
        self._engine = state
        if self.page != "cockpit":
            return
        self._render_cockpit()
        local = (self.status or {}).get("runtime") == "local"
        ready = (self.status or {}).get("ready")
        if (local and ready and state.get("engine_state") != "running"
                and not self._engine_start_attempted):
            # First arrival in the cockpit on a fresh launch: start listening by itself.
            self._engine_start_attempted = True
            try:
                self._engine = await asyncio.to_thread(self.api.engine_start)
                self._render_cockpit()
            except ApiError:
                pass

    def _render_cockpit(self) -> None:
        if not self.status:
            return
        cloud = self.status.get("runtime") == "modal"
        state = self._engine or {}
        running = state.get("engine_state") == "running"
        status_el = self.query_one("#cockpit-status", Static)
        playing_el = self.query_one("#cockpit-playing", Static)
        pick_el = self.query_one("#cockpit-pick", Static)
        start_btn = self.query_one("#cockpit-start", Button)
        galaxy_btn = self.query_one("#open-galaxy", Button)
        if cloud:
            status_el.update("[#7dffb2]●[/] Running in the cloud — play your playlist on any device. "
                             "You can close this window whenever you like.")
            playing_el.update("[dim]Spotify playback is watched in the cloud. Open the galaxy to "
                              "watch picks live.[/]")
            pick_el.update("")
            start_btn.display = False
            galaxy_btn.display = True
        else:
            if running:
                status_el.update("[#7dffb2]●[/] Listening on this computer — keep this window open. "
                                 "Play your playlist in Spotify on any device.")
            else:
                status_el.update("[#ffd166]●[/] Not listening on this computer yet — press Start "
                                 "listening, or check the log below.")
            start_btn.display = not running
            galaxy_btn.display = bool(self.status.get("ui_built"))
            now = state.get("now_playing")
            if now and now.get("title"):
                text = f"[b]Now playing:[/b] {rich_escape(str(now.get('title', '')))}"
                if now.get("artist"):
                    text += f" — {rich_escape(str(now.get('artist', '')))}"
                playing_el.update(text)
            elif running:
                playing_el.update("[dim]Nothing playing yet — open Spotify and hit play on any song.[/]")
            else:
                playing_el.update("")
            decision = state.get("last_decision")
            chosen = (decision or {}).get("chosen") or {}
            if decision and chosen.get("title"):
                text = (f"[b]Latest pick:[/b] {rich_escape(str(chosen.get('title', '')))} — "
                        f"{rich_escape(str(chosen.get('artist', '')))}")
                if decision.get("reason_text"):
                    text += f"\n[dim]{rich_escape(str(decision.get('reason_text', '')))}[/]"
                pick_el.update(text)
                did = decision.get("id")
                if did and did != self._picked_seen:
                    self._picked_seen = did
                    self.notify(f"It's working! Queued: {chosen.get('title', '')} — {chosen.get('artist', '')}",
                                title="First pick", timeout=6, markup=False)
            elif running:
                pick_el.update("[dim]Waiting for the first pick — play something in Spotify.[/]")
            else:
                pick_el.update("")
        logs = tuple(state.get("logs") or ())
        if logs != self._engine_logs_seen:
            self._engine_logs_seen = logs
            log_widget = self.query_one("#cockpit-log", RichLog)
            log_widget.clear()
            if not logs:
                log_widget.write("Engine log will appear here.")
            for line in logs[-16:]:
                log_widget.write(str(line))

    # ------------------------------------------------------------------ extras

    async def _save_discord(self) -> None:
        token = self.query_one("#discord-token", Input).value.strip()
        channel = self.query_one("#discord-channel", Input).value.strip()
        owner = self.query_one("#discord-owner", Input).value.strip()
        if not (token and channel.isdigit() and owner.isdigit()):
            self._note("#discord-note", "Paste the bot token, and check both IDs are digits only.", "bad")
            return
        self._note("#discord-note", "Sending a test message…")
        try:
            res = await asyncio.to_thread(self.api.discord, token, channel, owner)
        except ApiError as exc:
            self._note("#discord-note", str(exc), "bad")
            return
        ok = bool(res.get("ok"))
        self._note("#discord-note", res.get("message") or ("Saved." if ok else "Couldn't verify Discord."),
                   "good" if ok else "bad")
        if ok:
            self.query_one("#discord-token", Input).value = ""
            await self._refresh_status_quiet()

    async def _save_lastfm(self) -> None:
        inp = self.query_one("#lastfm-key", Input)
        key = inp.value.strip()
        if not key:
            self._note("#lastfm-note", "Paste your Last.fm API key first.", "bad")
            return
        self._note("#lastfm-note", "Saving…")
        try:
            res = await asyncio.to_thread(self.api.lastfm, key)
        except ApiError as exc:
            self._note("#lastfm-note", str(exc), "bad")
            return
        ok = bool(res.get("ok"))
        self._note("#lastfm-note", res.get("message") or ("Saved." if ok else "Couldn't save."),
                   "good" if ok else "bad")
        if ok:
            inp.value = ""
            await self._refresh_status_quiet()

    async def _refresh_status_quiet(self) -> None:
        try:
            st = await asyncio.to_thread(self.api.status)
        except ApiError:
            return
        if st != self.status:
            self.status = st
            self._apply_status()

    # ------------------------------------------------------------------ polling

    async def _tick(self) -> None:
        if self._tick_busy or not self._booted:
            return
        self._tick_busy = True
        try:
            self._ticks += 1
            # Setup status (skip when it can't have changed and we're in the cockpit).
            if self.page != "cockpit" or self._signin_awaiting or self._job_watch or self._ticks % 4 == 0:
                try:
                    st = await asyncio.to_thread(self.api.status)
                    self._clear_offline()
                    if st != self.status:
                        was = self.status or {}
                        self.status = st
                        self._apply_status()
                        # If a playlist appeared (e.g. saved from the browser page), keep navigation sane.
                        if not was.get("ready") and st.get("ready") and self.page in ORDER:
                            pass
                except ApiError as exc:
                    self._show_offline(str(exc))
            if self._signin_awaiting and self.status:
                if self.status.get("done", {}).get("signin"):
                    self._signin_succeeded()
                elif self.status.get("signin_error"):
                    self._signin_awaiting = False
                    self._note("#signin-note", self.status["signin_error"], "bad")
                elif self._signin_custom and not self.status.get("signin_waiting"):
                    self._signin_awaiting = False
                    if not self.status.get("done", {}).get("signin"):
                        self._note("#signin-note", "Sign-in didn't finish. Press Sign in again.", "bad")
            if self._job_watch:
                await self._poll_job()
            if self.page == "cockpit":
                await self._poll_engine()
            if self.page == "keys" and self.status and not self.status.get("done", {}).get("keys"):
                await self._watch_clipboard()
        finally:
            self._tick_busy = False

    async def _watch_clipboard(self) -> None:
        clip = await asyncio.to_thread(read_clipboard)
        cid = (clip or "").strip()
        if not cid or cid == self._clip_last:
            return
        self._clip_last = cid
        if not CLIENT_ID_RE.fullmatch(cid):
            return
        inp = self.query_one("#client-id", Input)
        if not inp.value.strip() or self._clipboard_autofill:
            inp.value = cid
            self._clipboard_autofill = True
            self._note("#keys-note", "Caught a Client ID from your clipboard — press Enter or Save to use it.")
