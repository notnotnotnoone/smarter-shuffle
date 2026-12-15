import pytest

from shuffle.engine.picking import band_odds, roll_band, roll_side


def test_band_odds_at_default_reach():
    assert band_odds(0.3) == pytest.approx({"near": 0.7, "mid": 0.195, "far": 0.105})


def test_roll_side_uses_blend_and_falls_back():
    assert roll_side(0.33, True, True, rng=lambda: 0.1) == "old"
    assert roll_side(0.33, True, True, rng=lambda: 0.9) == "new"
    assert roll_side(1.0, False, True, rng=lambda: 0.0) == "new"
    assert roll_side(0.0, True, False, rng=lambda: 0.9) == "old"
    assert roll_side(0.5, False, False) == ""


def test_roll_band_steps_nearer_when_empty():
    assert roll_band(1.0, {"near", "mid", "far"}, rng=lambda: 0.99) == "far"
    assert roll_band(1.0, {"near", "mid"}, rng=lambda: 0.99) == "mid"
    assert roll_band(0.0, {"far"}, rng=lambda: 0.0) == "far"
    assert roll_band(0.3, set()) is None
