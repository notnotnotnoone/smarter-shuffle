"""Verify Discord remote credentials and send a real test message.

Uses Discord's REST API directly (no gateway, no discord.py), so it is fast and
returns a plain-English reason for every failure the wizard can hit.
"""

from __future__ import annotations

import requests

API = "https://discord.com/api/v10"

SETUP_HELP = """\
How to get these three values:
  1) Bot token: https://discord.com/developers/applications -> New Application
     -> Bot -> Reset Token (copy it).
  2) Invite the bot: OAuth2 -> URL Generator -> scope `bot` (+ `applications.commands`),
     permissions: View Channels, Send Messages -> open the URL and pick your server.
  3) Channel & user IDs: Discord Settings -> Advanced -> turn on Developer Mode, then
     right-click the channel / your name -> Copy ID."""


def _explain(resp: requests.Response, what: str) -> str:
    try:
        code = resp.json().get("code")
    except ValueError:
        code = None
    if resp.status_code == 401:
        return "Discord rejected the bot token. Re-copy it (Bot -> Reset Token) with no extra spaces."
    if resp.status_code == 404 and what == "channel":
        return ("Channel not found. Check the Channel ID (Developer Mode -> right-click the channel -> Copy ID), "
                "and make sure the bot was invited to that server.")
    if resp.status_code == 403 or code in (50001, 50013):
        return ("The bot can't see or post in that channel. Invite it to the server, then give it "
                "View Channel + Send Messages on that channel.")
    if resp.status_code == 429:
        return "Discord is rate-limiting us. Wait a few seconds and try again."
    return f"Discord returned HTTP {resp.status_code} while checking the {what}."


def check_discord(token: str, channel_id: str, owner_id: str, timeout: float = 10.0) -> tuple[bool, str]:
    """Return (ok, message). On success a test message has been posted to the channel."""
    headers = {"Authorization": f"Bot {token.strip()}", "User-Agent": "smarter-shuffle-setup"}
    try:
        me = requests.get(f"{API}/users/@me", headers=headers, timeout=timeout)
        if not me.ok:
            return False, _explain(me, "token")
        bot_name = me.json().get("username", "bot")

        ch = requests.get(f"{API}/channels/{channel_id}", headers=headers, timeout=timeout)
        if not ch.ok:
            return False, _explain(ch, "channel")
        ch_name = ch.json().get("name", channel_id)

        msg = requests.post(
            f"{API}/channels/{channel_id}/messages",
            headers=headers,
            timeout=timeout,
            json={
                "content": f"<@{owner_id}> Smarter Shuffle test message. "
                           "If you were pinged, the Discord remote is set up correctly.",
                "allowed_mentions": {"users": [str(owner_id)]},
            },
        )
        if not msg.ok:
            return False, _explain(msg, "channel")
    except requests.RequestException as exc:
        return False, f"Couldn't reach Discord ({exc.__class__.__name__}). Check your internet connection."
    return True, (f"Sent a test message as '{bot_name}' to #{ch_name}. "
                  "Check Discord: you should have been @mentioned. If not, your User ID is wrong.")
