def test_fuse_prefers_close():
    from brain import score_candidate
    s = score_candidate([1, 0], [1, 0], yt_rank=0.5, novelty=0.5)
    s2 = score_candidate([0, 1], [1, 0], yt_rank=0.5, novelty=0.5)
    assert s > s2


def test_pick_empty_returns_none():
    from brain import pick_with_chaos
    assert pick_with_chaos([]) is None
    assert pick_with_chaos([], chaos=0.0) is None


def test_pick_single_returns_it():
    from brain import pick_with_chaos
    only = {"score": 0.5}
    assert pick_with_chaos([only], chaos=0.0) is only


def test_pick_top_score_no_chaos():
    from brain import pick_with_chaos
    items = [{"score": 0.1}, {"score": 0.9}, {"score": 0.5}]
    assert pick_with_chaos(items, chaos=0.0) == {"score": 0.9}
