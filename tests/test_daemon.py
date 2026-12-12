def test_grade_reward():
    from daemon import grade_reward
    assert grade_reward(8000, 200000, False) == -1.0
    assert grade_reward(40000, 200000, False) == -0.3
    assert grade_reward(None, 200000, False) == 1.0
    assert grade_reward(None, 200000, True) == 2.5
