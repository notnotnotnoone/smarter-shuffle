def grade_reward(skipped_at_ms, duration_ms: int, replayed: bool) -> float:
    if replayed:
        return 2.5
    if skipped_at_ms is None:
        return 1.0
    if skipped_at_ms <= 15000:
        return -1.0
    if skipped_at_ms <= 60000:
        return -0.3
    pct = skipped_at_ms / max(1, duration_ms)
    return 1.0 if pct >= 0.8 else 0.0


def should_trigger(context_track_ids: list[str], seed_id: str) -> bool:
    return seed_id in context_track_ids


def poll_loop(sp, seed_playlist_id: str):
    import time
    last_id = None
    while True:
        cur = sp.current_playback()
        time.sleep(5)
