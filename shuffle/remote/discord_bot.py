"""Discord remote: each pick with buttons, plus /status, /pause and /resume.

The bot connects out to Discord, so nothing on this computer is exposed. Only
the owner is obeyed, and any Discord failure leaves the engine running.
"""

import asyncio
import logging
import threading

from shuffle.engine import explain
from shuffle import store

log = logging.getLogger(__name__)

BUTTONS = (("More like this", "more:{}"), ("Not this", "not:{}"), ("Wilder", "wilder"),
           ("Calmer", "calmer"), ("More old", "moreold"), ("More new", "morenew"))
NUDGES = {"wilder": ("reach", 0.1), "calmer": ("reach", -0.1),
          "moreold": ("blend", 0.1), "morenew": ("blend", -0.1)}


class Actions:
    """What the buttons do to playback and taste."""

    def __init__(self, sp, db_path: str):
        self.sp, self.db_path = sp, db_path

    def playing(self) -> str | None:
        return ((self.sp.current_playback() or {}).get("item") or {}).get("id")

    def like(self, track_id: str) -> None:
        store.log_play(self.db_path, track_id, None, 0, 2.5)

    def skip(self, track_id: str) -> None:
        store.log_play(self.db_path, track_id, 0, 0, -1.0)
        self.sp.next_track()


def handle_button(custom_id: str, user_id: int, owner_id: int, controls, actions) -> str | None:
    if user_id != owner_id:
        return None
    kind, _, track_id = custom_id.partition(":")
    if kind == "more" and track_id:
        actions.like(track_id)
        return "Got it — more like this."
    if kind == "not" and track_id:
        if actions.playing() == track_id:
            actions.skip(track_id)
            return "Skipped."
        controls.veto(track_id)
        return "It'll be skipped when it comes up."
    if kind in NUDGES:
        name, delta = NUDGES[kind]
        value = controls.nudge(name, delta)
        return f"{'Reach' if name == 'reach' else 'Old songs'} now {value:g}."
    return None


def handle_command(name: str, user_id: int, owner_id: int, controls, status_fn) -> str | None:
    if user_id != owner_id:
        return None
    if name == "pause":
        controls.set_paused(True)
        return "Paused. Nothing new gets queued until /resume."
    if name == "resume":
        controls.set_paused(False)
        return "Queuing again."
    if name != "status":
        return None
    info = status_fn()
    counts = ", ".join(f"{band} {info['pool'].get(band, 0)}" for band in ("near", "mid", "far", "old"))
    return "\n".join([
        f"{'Paused' if controls.paused else 'Running'}.",
        f"Now playing: {info['now'] or 'nothing from the seed playlist'}",
        f"Reach {controls.reach:g}, old songs {controls.blend:g}",
        f"Ready to queue: {counts}",
    ])


def pick_message(reason: dict, track_id: str) -> tuple[str, list[tuple[str, str]]]:
    return (explain.to_playlist_desc(reason),
            [(label, cid.format(track_id)) for label, cid in BUTTONS])


class Bot:
    """Runs a discord.py client on its own thread. Call it to post a pick."""

    def __init__(self, token, channel_id, owner_id, controls, actions, status_fn):
        import discord
        from discord import app_commands

        self.channel_id, self.owner_id = channel_id, owner_id
        self.controls, self.actions, self.status_fn = controls, actions, status_fn
        self.client = discord.Client(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self.client)
        self._synced = False
        self._register(discord)
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._run, args=(token,),
                                       name="discord-remote", daemon=True)
        self.thread.start()

    def _register(self, discord) -> None:
        def command(name, description):
            async def run(interaction):
                await self._reply(interaction, handle_command, name,
                                  self.controls, self.status_fn)

            self.tree.command(name=name, description=description)(run)

        command("status", "What is playing and how the engine is set")
        command("pause", "Stop queuing songs")
        command("resume", "Start queuing again")

        @self.client.event
        async def on_interaction(interaction):
            if interaction.type == discord.InteractionType.component:
                await self._reply(interaction, handle_button,
                                  (interaction.data or {}).get("custom_id", ""),
                                  self.controls, self.actions)

        @self.client.event
        async def on_ready():
            if self._synced:
                return
            try:
                # Guild commands show up at once; global ones can take an hour.
                channel = await self.client.fetch_channel(self.channel_id)
                self.tree.copy_global_to(guild=channel.guild)
                await self.tree.sync(guild=channel.guild)
                self._synced = True
                log.info("Discord remote connected")
            except Exception as exc:
                log.warning("Discord channel setup failed: %s", exc)

    async def _reply(self, interaction, handler, key, *args) -> None:
        if interaction.user.id != self.owner_id:
            return
        try:
            # Discord wants an answer within 3 seconds; Spotify may be slower.
            await interaction.response.defer(ephemeral=True, thinking=True)
            text = await asyncio.to_thread(handler, key, interaction.user.id,
                                           self.owner_id, *args)
            await interaction.followup.send(text or "That button no longer works.", ephemeral=True)
        except Exception as exc:
            log.warning("Discord action %s failed: %s", key, exc)

    def _run(self, token) -> None:
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self.client.start(token))
        except Exception as exc:
            log.warning("Discord remote unavailable: %s", exc)

    async def _post(self, reason: dict, track_id: str) -> None:
        import discord

        text, buttons = pick_message(reason, track_id)
        view = discord.ui.View(timeout=None)
        for label, custom_id in buttons:
            view.add_item(discord.ui.Button(label=label, custom_id=custom_id))
        try:
            channel = await self.client.fetch_channel(self.channel_id)
            await channel.send(text, view=view)
        except Exception as exc:
            log.warning("Could not post the pick to Discord: %s", exc)

    def __call__(self, reason: dict, track_id: str) -> None:
        if self.client.is_ready() and self.loop.is_running():
            asyncio.run_coroutine_threadsafe(self._post(reason, track_id), self.loop)

    def stop(self) -> None:
        try:
            if self.loop.is_running():
                # Build the coroutine on the loop, so none is left over if it just ended.
                self.loop.call_soon_threadsafe(
                    lambda: asyncio.ensure_future(self.client.close()))
            self.thread.join(timeout=5)
        except Exception as exc:
            log.debug("Discord remote did not stop cleanly: %s", exc)


def start_from_env(env, controls, actions, status_fn) -> Bot | None:
    """A running Bot, or None when the remote is not (fully) set up."""
    token = (env.get("DISCORD_BOT_TOKEN") or "").strip()
    if not token:
        return None
    try:
        channel_id = int(env.get("DISCORD_CHANNEL_ID") or "")
        owner_id = int(env.get("DISCORD_OWNER_ID") or "")
        return Bot(token, channel_id, owner_id, controls, actions, status_fn)
    except ValueError:
        log.warning("Discord remote needs numeric DISCORD_CHANNEL_ID and DISCORD_OWNER_ID")
    except Exception as exc:
        log.warning("Discord remote unavailable: %s", exc)
    return None
