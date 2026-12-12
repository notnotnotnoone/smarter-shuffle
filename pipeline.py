"""End-to-end queue pipeline: taste -> rank -> map -> queue -> describe.

All Spotify/network access is injectable for offline tests. queue_next
never raises and never blocks the queue on embedding: any embedding
failure falls back to the dumb top candidate immediately. No LLM.
"""

import spotify_map

ZERO = [0.0] * 128


def _vecs_for(ids_or_metas, meta_fn):
    import embed

    vecs = []
    for item in ids_or_metas or []:
        try:
            if isinstance(item, dict) and "title" in item:
                meta = item
            else:
                meta = (meta_fn(item) if meta_fn else None) or {}
            v = embed.get_vector(meta.get("title", ""), meta.get("artist", ""))
        except Exception:
            v = None
        if v is not None:
            vecs.append(v)
    return vecs


def build_taste(db_path, og_tracks, meta_fn):
    """Return (session_vec, longtime_vec, og_vec), each 128-d.

    liked = reward >= 1.0, disliked = reward < 0. Session = last 5 liked
    (get_recent is newest-first). Vectors via embed.get_vector, None
    skipped; empty sides fall back to [0.0]*128. Never raises.
    """
    try:
        import store
        import brain

        try:
            plays = store.get_recent(db_path, 100000)
        except Exception:
            plays = []
        liked = [p for p in plays if (p.get("reward") or 0) >= 1.0]
        disliked = [p for p in plays if (p.get("reward") or 0) < 0]

        pos_session = _vecs_for([p.get("track_id") for p in liked[:5]], meta_fn)
        pos_all = _vecs_for([p.get("track_id") for p in liked], meta_fn)
        neg = _vecs_for([p.get("track_id") for p in disliked], meta_fn)
        og_vecs = _vecs_for(list(og_tracks or []), meta_fn)

        try:
            session_vec = brain.build_session_vec(pos_session, neg) if pos_session else list(ZERO)
        except Exception:
            session_vec = list(ZERO)
        try:
            longtime_vec = brain.build_session_vec(pos_all, neg) if pos_all else list(ZERO)
        except Exception:
            longtime_vec = list(ZERO)
        try:
            if og_vecs:
                import numpy as np

                og_vec = np.mean(og_vecs, axis=0).tolist()
            else:
                og_vec = list(ZERO)
        except Exception:
            og_vec = list(ZERO)
        return session_vec, longtime_vec, og_vec
    except Exception:
        return list(ZERO), list(ZERO), list(ZERO)


def rank_and_pick(cands, session_vec, meta_fn=None):
    """Score candidates, chaos-pick, build a reason dict.

    yt_rank by order (first = highest), novelty 0.5 default. Returns
    (pick, reason) or (None, None) on empty input. Never raises.
    """
    try:
        import brain
        import embed
        import explain

        cands = list(cands or [])
        if not cands or not session_vec:
            return None, None
        n = len(cands)
        scored = []
        for i, c in enumerate(cands):
            try:
                v = embed.get_vector(c.get("title", ""), c.get("artist", ""))
            except Exception:
                v = None
            if v is None:
                v = list(ZERO)
            yt_rank = 1.0 - (i / n)
            try:
                s = brain.score_candidate(v, session_vec, yt_rank, 0.5)
            except Exception:
                s = yt_rank
            scored.append({**c, "score": s})
        pick = brain.pick_with_chaos(scored)
        if pick is None:
            return None, None
        top = max(scored, key=lambda x: x["score"])
        wildcard = pick.get("yt_id") != top.get("yt_id")
        reason = explain.make_reason(
            pick,
            {"title": top.get("title", "")},
            {"title": pick.get("artist", "")},
            wildcard,
            pick["score"],
        )
        return pick, reason
    except Exception:
        return None, None


def _default_cand_fn(seed_ids, meta_fn):
    """Bridge Spotify seed ids -> ytmusic videoIds -> candidates. Never raises."""
    try:
        import candidates as _c

        vids = []
        try:
            from ytmusicapi import YTMusic

            yt = YTMusic()
            for sid in (seed_ids or [])[:3]:
                try:
                    meta = (meta_fn(sid) if meta_fn else None) or {}
                except Exception:
                    continue
                q = f"{meta.get('artist', '')} {meta.get('title', '')}".strip()
                if not q:
                    continue
                try:
                    res = yt.search(q, filter="songs", limit=1)
                except Exception:
                    continue
                if res and isinstance(res, list) and isinstance(res[0], dict):
                    vid = res[0].get("videoId")
                    if vid:
                        vids.append(vid)
        except Exception:
            pass
        return _c.get_candidates(vids)
    except Exception:
        return []


def queue_next(sp, db_path, seed_spotify_ids, og_tracks, meta_fn,
               cand_fn=None, desc_fn=None, playlist_id=None):
    """Full queue step. Returns reason dict or None. Never raises.

    cand_fn(seed_ids) -> cands injectable (default: ytmusic bridge).
    desc_fn(text) injectable; default writes via
    sp.playlist_change_details when playlist_id is given. Description
    capped at 300 chars. Embedding failure -> dumb first candidate.
    """
    try:
        import brain
        import explain

        try:
            cands = cand_fn(list(seed_spotify_ids or [])) if cand_fn else _default_cand_fn(seed_spotify_ids, meta_fn)
        except Exception:
            cands = []
        if not cands:
            return None

        pick, reason = None, None
        try:
            session_vec, longtime_vec, og_vec = build_taste(db_path, og_tracks, meta_fn)
            final = brain.blend_final(session_vec, longtime_vec, og_vec)
            pick, reason = rank_and_pick(cands, final, meta_fn)
        except Exception:
            pick, reason = None, None
        if pick is None:
            # Dumb-candidate fallback: never block the queue on embedding.
            pick = cands[0]
            reason = explain.make_reason(
                pick,
                {"title": pick.get("artist", "")},
                {"title": pick.get("artist", "")},
                True,
                0.0,
            )

        mapped = spotify_map.map_to_spotify(sp, pick.get("title", ""), pick.get("artist", ""))
        if mapped is None:
            return None
        try:
            sp.add_to_queue(mapped["uri"])
        except Exception:
            return None

        try:
            desc = explain.to_playlist_desc(reason)[:300]
            if desc_fn is not None:
                desc_fn(desc)
            elif playlist_id is not None and hasattr(sp, "playlist_change_details"):
                sp.playlist_change_details(playlist_id, description=desc)
        except Exception:
            pass
        return reason
    except Exception:
        return None
