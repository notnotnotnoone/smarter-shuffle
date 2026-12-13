import app_gui
import daemon
import pool
import remote_discord as rd
import store
from config import DiscoveryConfig
from controls import Controls

OWNER, OTHER = 1, 2


def controls(tmp_path):
    return Controls(str(tmp_path / "s.db"), DiscoveryConfig())


class SP:
    def __init__(self, playing=None):
        self.playing, self.skips = playing, 0

    def current_playback(self):
        return {"item": {"id": self.playing}} if self.playing else None

    def next_track(self):
        self.skips += 1


class Liked:
    def __init__(self):
        self.liked = []

    def like(self, tid):
        self.liked.append(tid)


def status():
    return {"now": "Song by Band", "pool": {"near": 3, "old": 2}}


def test_other_users_are_ignored(tmp_path):
    c = controls(tmp_path)
    assert rd.handle_button("wilder", OTHER, OWNER, c, Liked()) is None
    assert c.reach == 0.3
    assert rd.handle_command("pause", OTHER, OWNER, c, status) is None and not c.paused


def test_wilder_calmer_and_blend_nudge_settings(tmp_path):
    c = controls(tmp_path)
    assert rd.handle_button("wilder", OWNER, OWNER, c, None) == "Reach now 0.4."
    assert rd.handle_button("calmer", OWNER, OWNER, c, None) == "Reach now 0.3."
    assert rd.handle_button("moreold", OWNER, OWNER, c, None) == "Old songs now 0.43."
    assert rd.handle_button("morenew", OWNER, OWNER, c, None) == "Old songs now 0.33."


def test_not_this_skips_if_playing_else_vetoes(tmp_path):
    db = str(tmp_path / "s.db")
    c = controls(tmp_path)
    sp = SP(playing="t1")
    actions = rd.Actions(sp, db)
    assert rd.handle_button("not:t1", OWNER, OWNER, c, actions) == "Skipped."
    assert sp.skips == 1 and store.get_all(db)[0]["reward"] == -1.0
    assert rd.handle_button("not:t2", OWNER, OWNER, c, actions) == "It'll be skipped when it comes up."
    assert c.is_vetoed("t2") and sp.skips == 1


def test_more_like_this_logs_strong_like(tmp_path):
    actions = Liked()
    reply = rd.handle_button("more:t1", OWNER, OWNER, controls(tmp_path), actions)
    assert reply == "Got it — more like this." and actions.liked == ["t1"]
    db = str(tmp_path / "s.db")
    rd.Actions(SP(), db).like("t1")
    assert store.get_all(db)[0]["reward"] == 2.5


def test_status_pause_and_resume(tmp_path):
    c = controls(tmp_path)
    text = rd.handle_command("status", OWNER, OWNER, c, status)
    for part in ("Song by Band", "Reach 0.3", "old songs 0.33", "near 3", "mid 0", "far 0", "old 2"):
        assert part in text
    rd.handle_command("pause", OWNER, OWNER, c, status)
    assert c.paused and "Paused" in rd.handle_command("status", OWNER, OWNER, c, status)
    rd.handle_command("resume", OWNER, OWNER, c, status)
    assert not c.paused


def test_pick_message_has_all_six_buttons():
    reason = {"track": "Song", "artist": "Band", "side": "new", "band": "mid", "via": "similar to X"}
    text, buttons = rd.pick_message(reason, "t1")
    assert text == "New: Song by Band (similar to X)."
    assert [b[1] for b in buttons] == ["more:t1", "not:t1", "wilder", "calmer", "moreold", "morenew"]


def test_bot_only_starts_with_a_complete_setup(tmp_path):
    c = controls(tmp_path)
    assert rd.start_from_env({}, c, None, status) is None
    assert rd.start_from_env({"DISCORD_BOT_TOKEN": "x"}, c, None, status) is None
    assert rd.start_from_env({"DISCORD_BOT_TOKEN": "x", "DISCORD_CHANNEL_ID": "abc",
                              "DISCORD_OWNER_ID": "1"}, c, None, status) is None


def test_bad_token_does_not_break_the_engine(tmp_path, monkeypatch):
    import discord

    async def refuse(self, *a, **k):
        raise discord.LoginFailure("bad token")

    monkeypatch.setattr(discord.Client, "start", refuse)
    bot = rd.start_from_env({"DISCORD_BOT_TOKEN": "x", "DISCORD_CHANNEL_ID": "5",
                             "DISCORD_OWNER_ID": "1"}, controls(tmp_path), None, status)
    bot({"track": "a", "artist": "b", "side": "new", "band": "near", "via": "v"}, "t1")
    bot.stop()


def test_engine_posts_picks_and_stops_the_bot(tmp_path, monkeypatch):
    import pipeline
    from test_engine_wiring import run_engine

    class Bot:
        posted, stopped = [], False

        def __call__(self, reason, tid):
            self.posted.append((reason["track"], tid))

        def stop(self):
            self.stopped = True

    bot = Bot()
    monkeypatch.setattr(rd, "start_from_env", lambda *a: bot)

    def from_pool(*a, **kw):
        kw["on_decision"]([], {}, {"id": "t9"}, {"track": "x"})

    monkeypatch.setattr(pipeline, "queue_from_pool", from_pool)
    run_engine(tmp_path, monkeypatch, lambda kw, filler: kw["queue_fn"]("p", 1.0))
    assert bot.posted == [("x", "t9")] and bot.stopped


def test_launcher_exports_remote_keys(monkeypatch):
    for name in ("DISCORD_BOT_TOKEN", "LASTFM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    import os

    app_gui.export_env({"discord_token": "tok", "lastfm_key": ""})
    assert os.environ["DISCORD_BOT_TOKEN"] == "tok" and "LASTFM_API_KEY" not in os.environ
    monkeypatch.delenv("DISCORD_BOT_TOKEN")
