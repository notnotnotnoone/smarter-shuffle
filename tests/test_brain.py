def test_fuse_prefers_close():
    from brain import score_candidate
    s = score_candidate([1, 0], [1, 0], yt_rank=0.5, novelty=0.5)
    s2 = score_candidate([0, 1], [1, 0], yt_rank=0.5, novelty=0.5)
    assert s > s2
