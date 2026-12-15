def test_fuse_prefers_close():
    from shuffle.engine.brain import score_candidate
    s = score_candidate([1, 0], [1, 0], yt_rank=0.5, novelty=0.5)
    s2 = score_candidate([0, 1], [1, 0], yt_rank=0.5, novelty=0.5)
    assert s > s2


def test_pick_empty_returns_none():
    from shuffle.engine.brain import pick_with_chaos
    assert pick_with_chaos([]) is None
    assert pick_with_chaos([], chaos=0.0) is None


def test_pick_single_returns_it():
    from shuffle.engine.brain import pick_with_chaos
    only = {"score": 0.5}
    assert pick_with_chaos([only], chaos=0.0) is only


def test_pick_top_score_no_chaos():
    from shuffle.engine.brain import pick_with_chaos
    items = [{"score": 0.1}, {"score": 0.9}, {"score": 0.5}]
    assert pick_with_chaos(items, chaos=0.0) == {"score": 0.9}


def test_build_session_vec_neg_only_repels():
    from shuffle.engine.brain import build_session_vec
    v = build_session_vec([], [[1.0, -2.0]])
    assert v[0] < 0 and v[1] > 0


def test_blend_final_handles_512d_with_128d_zero_fallback():
    from shuffle.engine.brain import blend_final
    clap_vec = [1.0] * 512
    zero_128 = [0.0] * 128
    out = blend_final(clap_vec, clap_vec, zero_128)
    assert len(out) == 512
    assert abs(out[0] - 0.85) < 1e-6
