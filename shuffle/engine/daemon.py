import logging

log = logging.getLogger(__name__)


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


def poll_loop(sp, seed_playlist_id: str, db_path: str = "store.db",
             queue_fn=None, desc_fn=None, interval: float = 5,
             max_iters: int | None = None, stop_event=None,
             on_tick=None, on_grade=None, should_skip=None):
    """Real poll loop: detect skip/finish/replay, grade, log, optionally queue.

    queue_fn(prev_track_id: str, reward: float) -> reason dict | None
    desc_fn(reason: dict) -> str (playlist description text, already capped)
    should_skip(track_id) -> True skips that track as soon as it is seen playing.
    on_tick(playback) sees every poll; on_grade(track_id, reward, skipped_at_ms)
    sees every graded track.
    Rate-limits desc_fn to once per 60s. Never raises on Spotify blips
    (backoff), never blocks queue on embedding (caller's job).
    """
    import time
    from shuffle import store

    try:
        store.init_db(db_path)
    except Exception:
        pass

    last = None  # {track_id, progress_ms, duration_ms, replayed}
    last_desc = 0.0
    backoff = interval
    iters = 0

    def _parse(cur):
        if not cur or not cur.get("item"):
            return None
        item = cur["item"]
        return {
            "track_id": item.get("id"),
            "progress_ms": cur.get("progress_ms") or 0,
            "duration_ms": item.get("duration_ms") or 0,
            "context_uri": (cur.get("context") or {}).get("uri", ""),
        }

    while True:
        if max_iters is not None and iters >= max_iters:
            break
        if stop_event is not None and getattr(stop_event, "is_set", lambda: False)():
            break
        iters += 1
        try:
            playback = sp.current_playback()
            if on_tick is not None:
                try:
                    on_tick(playback)
                except Exception as exc:
                    log.debug("on_tick failed: %s", exc)
            cur = _parse(playback)
        except Exception as exc:
            log.warning("Spotify playback poll failed (backoff %ss): %s", backoff, exc)
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)
            continue
        backoff = interval

        if should_skip is not None and cur and cur["track_id"]:
            try:
                if should_skip(cur["track_id"]):
                    sp.next_track()
            except Exception as exc:
                log.warning("Skip failed: %s", exc)

        if cur is None or not cur["track_id"]:
            time.sleep(interval)
            continue

        if last is None:
            last = {**cur, "replayed": False}
            time.sleep(interval)
            continue

        if cur["track_id"] == last["track_id"]:
            # Scrubbed back >5s -> obsessed, mark replay.
            if cur["progress_ms"] < last["progress_ms"] - 5000:
                last["replayed"] = True
            last["progress_ms"] = cur["progress_ms"]
            last["duration_ms"] = cur["duration_ms"] or last["duration_ms"]
            time.sleep(interval)
            continue

        # Track changed -> grade the previous one.
        prev = last
        dur = prev["duration_ms"] or cur["duration_ms"] or 0
        prog = prev["progress_ms"] or 0
        replayed = bool(prev.get("replayed"))
        # Within 10s of the end (or >=80% with generous dur) counts as finished.
        finished = dur and prog >= max(dur - 10000, int(dur * 0.8))
        skipped_at = None if (finished and not replayed) else prog
        try:
            reward = grade_reward(skipped_at, dur, replayed)
        except Exception:
            reward = 0.0
        try:
            store.log_play(db_path, prev["track_id"], skipped_at, dur, reward)
            log.info("Graded %s -> reward=%+.1f (skipped_at=%s, replayed=%s)",
                     prev["track_id"], reward, skipped_at, replayed)
        except Exception as exc:
            log.warning("Failed to log play %s: %s", prev["track_id"], exc)

        if on_grade is not None:
            try:
                on_grade(prev["track_id"], reward, skipped_at)
            except Exception as exc:
                log.debug("on_grade failed: %s", exc)

        # Queue next banger only when seed playlist is in context.
        try:
            ctx_ids = [cur.get("context_uri", ""), prev.get("context_uri", "")]
            triggered = any(seed_playlist_id and seed_playlist_id in c for c in ctx_ids)
            if triggered and queue_fn is not None:
                reason = queue_fn(prev["track_id"], reward)
                if reason:
                    log.info("Queued next track: %s", reason)
                now = time.monotonic()
                if reason and desc_fn is not None and (now - last_desc) >= 60:
                    try:
                        desc_fn(reason)
                        last_desc = now
                    except Exception as exc:
                        log.warning("desc_fn failed: %s", exc)
        except Exception as exc:
            log.warning("Queue trigger failed: %s", exc)

        last = {**cur, "replayed": False}
        time.sleep(interval)
