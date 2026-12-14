from unittest.mock import MagicMock, patch

import spotify_check as sc


def _resp(status, body=None):
    r = MagicMock(status_code=status, ok=status < 400)
    r.json.return_value = body or {}
    return r


def test_good_keys_return_token():
    with patch.object(sc.requests, "post", return_value=_resp(200, {"access_token": "abc"})):
        assert sc.check_keys("i", "s") == (True, "Spotify accepted your app keys.", "abc")


def test_bad_keys_fail_with_help():
    with patch.object(sc.requests, "post", return_value=_resp(400)):
        ok, msg, tok = sc.check_keys("i", "s")
    assert not ok and tok is None and "dashboard" in msg


def test_network_trouble_never_blocks_setup():
    with patch.object(sc.requests, "post", side_effect=sc.requests.ConnectionError()):
        assert sc.check_keys("i", "s")[0] is True


def test_playlist_found_and_private_are_both_ok():
    with patch.object(sc.requests, "get", return_value=_resp(200, {"name": "Mix", "tracks": {"total": 42}})):
        assert "Mix" in sc.check_playlist("p", "t")[1]
    with patch.object(sc.requests, "get", return_value=_resp(404)):
        ok, msg = sc.check_playlist("p", "t")
    assert ok and "private" in msg
