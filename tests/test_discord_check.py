from unittest.mock import MagicMock, patch

from shuffle.remote import discord_check as dc


def _resp(status, body=None):
    r = MagicMock(status_code=status, ok=status < 400)
    r.json.return_value = body or {}
    return r


def test_success_sends_message():
    with patch.object(dc.requests, "get", side_effect=[_resp(200, {"username": "b"}), _resp(200, {"name": "gen"})]), \
         patch.object(dc.requests, "post", return_value=_resp(200)) as post:
        ok, msg = dc.check_discord("t", "1", "2")
    assert ok and "#gen" in msg
    assert "<@2>" in post.call_args.kwargs["json"]["content"]


def test_bad_token():
    with patch.object(dc.requests, "get", return_value=_resp(401)):
        ok, msg = dc.check_discord("t", "1", "2")
    assert not ok and "token" in msg


def test_bad_channel():
    with patch.object(dc.requests, "get", side_effect=[_resp(200, {"username": "b"}), _resp(404)]):
        ok, msg = dc.check_discord("t", "1", "2")
    assert not ok and "Channel not found" in msg


def test_missing_permissions_on_post():
    with patch.object(dc.requests, "get", side_effect=[_resp(200, {"username": "b"}), _resp(200, {})]), \
         patch.object(dc.requests, "post", return_value=_resp(403, {"code": 50013})):
        ok, msg = dc.check_discord("t", "1", "2")
    assert not ok and "Send Messages" in msg
