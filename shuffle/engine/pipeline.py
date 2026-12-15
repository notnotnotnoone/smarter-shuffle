"""End-to-end queue pipeline: taste -> rank -> map -> queue -> describe.

All Spotify/network access is injectable for offline tests. queue_next
never raises and never blocks the queue on embedding: any embedding
failure falls back to the dumb top candidate immediately. No LLM.
"""

import logging
import random
import re
import time

from shuffle.music import spotify_map

log = logging.getLogger(__name__)

ZERO = [0.0] * 128


_VERSION = r"remaster(ed)?|live|edit|version|mix|acoustic|demo|mono|stereo"


def song_key(title: str, artist: str) -> tuple[str, str]:
    """Same song, same key: ignores "(Official Video)", "- Remastered" and the like."""
    t = (title or "").lower()
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)
    t = re.sub(rf"\s-\s[^-]*\b({_VERSION})\b.*$", " ", t)
    t = " ".join(t.split()) or (title or "").strip().lower()
    return t, (artist or "").strip().lower()


_norm_key = song_key


def make_is_known(known: dict, db_path: str, seen_tracks: set):
    """is_known(title, artist, tid=None): a song you have or have already heard."""
    from shuffle import store

    try:
        heard_ids = {p.get("track_id") for p in store.get_all(db_path)}
    except Exception:
        heard_ids = set()

    def is_known(title, artist, tid=None):
        key = song_key(title, artist)
        return (tid in known["ids"] or tid in heard_ids
                or key in known["songs"] or key in seen_tracks)

    return is_known


def _get_cached_features(
    title: str,
    artist: str,
    db_path: str | None = None,
    extract_fn=None,
) -> dict | None:
    from shuffle import store

    key = f"{artist} - {title}"
    if db_path:
        feat = store.get_track_features(db_path, key)
        if feat is not None:
            return feat
    if extract_fn is not None:
        try:
            feat = extract_fn(title, artist)
        except Exception as exc:
            log.debug("extract_fn failed for %s - %s: %s", artist, title, exc)
            feat = None
        if isinstance(feat, dict):
            if db_path:
                store.put_track_features(db_path, key, feat)
            return feat
    return None


def _get_cached_vector(title: str, artist: str, db_path: str | None = None, extract_fn=None):
    from shuffle.audio import embed
    from shuffle import store

    key = f"{artist} - {title}"
    if db_path:
        cached = store.get_embedding(db_path, key)
        if cached is not None:
            return cached
    if extract_fn is not None:
        feat = _get_cached_features(title, artist, db_path=db_path, extract_fn=extract_fn)
        if feat and feat.get("master_vec") is not None:
            return feat["master_vec"]
    v = embed.get_vector(title, artist)
    if v is not None and db_path:
        store.put_embedding(db_path, key, v)
    return v


def _resolve_meta(item, meta_fn):
    if isinstance(item, dict) and "title" in item:
        return item
    try:
        return (meta_fn(item) if meta_fn else None) or {}
    except Exception:
        return {}


def _vecs_for(ids_or_metas, meta_fn, db_path: str | None = None):
    vecs = []
    for item in ids_or_metas or []:
        try:
            meta = _resolve_meta(item, meta_fn)
            v = _get_cached_vector(meta.get("title", ""), meta.get("artist", ""), db_path=db_path)
        except Exception as exc:
            log.debug("Vector lookup failed for %r: %s", item, exc)
            v = None
        if v is not None:
            vecs.append(v)
    return vecs


def build_taste(db_path, og_tracks, meta_fn):
    """Return (session_vec, longtime_vec, og_vec).

    liked = reward >= 1.0, disliked = reward < 0. Session = last 5 liked
    (get_recent is newest-first). Vectors via SQLite cache -> embed.get_vector,
    None skipped; empty sides fall back to zero vectors matching the inferred
    embedding dimension (128 default). Never raises.
    """
    try:
        from shuffle import store
        from shuffle.engine import brain

        try:
            plays = store.get_recent(db_path, 100000)
        except Exception:
            plays = []
        liked = [p for p in plays if (p.get("reward") or 0) >= 1.0]
        disliked = [p for p in plays if (p.get("reward") or 0) < 0]

        pos_session = _vecs_for([p.get("track_id") for p in liked[:5]], meta_fn, db_path=db_path)
        pos_all = _vecs_for([p.get("track_id") for p in liked], meta_fn, db_path=db_path)
        neg = _vecs_for([p.get("track_id") for p in disliked], meta_fn, db_path=db_path)
        og_vecs = _vecs_for(list(og_tracks or []), meta_fn, db_path=db_path)

        sample = next((v for group in (pos_session, pos_all, neg, og_vecs) for v in group), None)
        dim = len(sample) if sample else 128
        zero = [0.0] * dim

        try:
            session_vec = brain.build_session_vec(pos_session, neg) if (pos_session or neg) else list(zero)
        except Exception as exc:
            log.warning("build_session_vec(session) failed: %s", exc)
            session_vec = list(zero)
        try:
            longtime_vec = brain.build_session_vec(pos_all, neg) if (pos_all or neg) else list(zero)
        except Exception as exc:
            log.warning("build_session_vec(longtime) failed: %s", exc)
            longtime_vec = list(zero)
        try:
            if og_vecs:
                import numpy as np

                og_vec = np.mean(og_vecs, axis=0).tolist()
            else:
                og_vec = list(zero)
        except Exception as exc:
            log.warning("og_vec mean failed: %s", exc)
            og_vec = list(zero)
        return session_vec, longtime_vec, og_vec
    except Exception as exc:
        log.warning("build_taste failed: %s", exc)
        return list(ZERO), list(ZERO), list(ZERO)


def rank_and_pick(cands, session_vec, meta_fn=None, *,
                  db_path: str | None = None,
                  top_pos: dict | None = None,
                  yt_source: dict | None = None,
                  recent_artists: set[str] | None = None,
                  extract_fn=None,
                  cur_features: dict | None = None,
                  vibe_sliders: dict[str, float] | None = None,
                  weights: dict[str, float] | None = None,
                  scored_out: list | None = None,
                  chaos: float = 0.2):
    """Score candidates via self-healing reranker, chaos-pick, and build a receipt.

    Dynamically re-normalizes weights across whichever modules returned data
    (galaxy proximity, HTDemucs stems, librosa DSP flow, Custom Vibe Axes /
    TikTok canary, yt_rank, novelty). Returns (pick, reason) or (None, None).
    """
    try:
        from shuffle.engine import brain
        from shuffle.engine import explain
        from shuffle import store
        from shuffle.audio import vibe_axes

        cands = list(cands or [])
        if not cands or not session_vec:
            return None, None
        n = len(cands)
        dim = len(session_vec)
        zero = [0.0] * dim

        axes = store.get_vibe_axes(db_path) if db_path else {}
        use_reranker = bool(extract_fn or cur_features or axes or weights)
        base_weights = weights or {
            "galaxy_proximity": 0.45,
            "stem_match": 0.20,
            "dsp_flow": 0.15,
            "vibe_axis": 0.20,
            "yt_rank": 0.15,
            "novelty": 0.10,
        }

        scored = []
        for i, c in enumerate(cands):
            title = c.get("title", "")
            artist = c.get("artist", "")
            feat = _get_cached_features(title, artist, db_path=db_path, extract_fn=extract_fn) if use_reranker else None
            try:
                v = (feat or {}).get("master_vec") or _get_cached_vector(title, artist, db_path=db_path)
            except Exception:
                v = None
            if v is None:
                v = list(zero)
            yt_rank = 1.0 - (i / n)
            if recent_artists is None:
                novelty = 0.5
            else:
                artist_key = (artist or "").strip().lower()
                novelty = 0.2 if (artist_key and artist_key in recent_artists) else 1.0

            try:
                if use_reranker:
                    prox = brain.cosine(v, session_vec)
                    stems = brain.stem_similarity(
                        (cur_features or {}).get("stems"),
                        (feat or {}).get("stems"),
                    )
                    dsp_s = brain.dsp_flow_score(
                        (cur_features or {}).get("dsp"),
                        (feat or {}).get("dsp"),
                    )
                    axis_s = vibe_axes.score_active_axes(v, axes, vibe_sliders)
                    canary_s = ((feat or {}).get("canary") or {}).get("canary_score")
                    vibe_sig = axis_s if axis_s is not None else canary_s
                    s = brain.rerank_candidate(
                        {
                            "galaxy_proximity": prox,
                            "stem_match": stems,
                            "dsp_flow": dsp_s,
                            "vibe_axis": vibe_sig,
                            "yt_rank": yt_rank,
                            "novelty": novelty,
                        },
                        base_weights,
                    )
                else:
                    s = brain.score_candidate(v, session_vec, yt_rank, novelty)
            except Exception:
                s = yt_rank
            scored.append({**c, "score": s, "cosine": brain.cosine(v, session_vec),
                           "yt_rank": yt_rank, "novelty": novelty})
        if scored_out is not None:
            scored_out.extend(scored)
        pick = brain.pick_with_chaos(scored, chaos)
        if pick is None:
            return None, None
        top = max(scored, key=lambda x: x["score"])
        wildcard = pick.get("yt_id") != top.get("yt_id")
        reason = explain.make_reason(
            pick,
            top_pos if (top_pos and top_pos.get("title")) else {"title": top.get("title", "")},
            yt_source if (yt_source and yt_source.get("title")) else {"title": pick.get("artist", "")},
            wildcard,
            pick["score"],
        )
        return pick, reason
    except Exception as exc:
        log.warning("rank_and_pick failed: %s", exc)
        return None, None


def _default_cand_fn(seed_ids, meta_fn):
    """Bridge Spotify seed ids -> ytmusic videoIds -> candidates. Never raises."""
    try:
        from shuffle.music import candidates as _c

        vids = []
        try:
            from ytmusicapi import YTMusic

            yt = YTMusic()
            for sid in (seed_ids or [])[:3]:
                meta = _resolve_meta(sid, meta_fn)
                q = f"{meta.get('artist', '')} {meta.get('title', '')}".strip()
                if not q:
                    continue
                try:
                    res = yt.search(q, filter="songs", limit=1)
                except Exception as exc:
                    log.debug("YTMusic search failed for %r: %s", q, exc)
                    continue
                if res and isinstance(res, list) and isinstance(res[0], dict):
                    vid = res[0].get("videoId")
                    if vid:
                        vids.append(vid)
        except Exception as exc:
            log.warning("YTMusic candidate bridge failed: %s", exc)
        return _c.get_candidates(vids)
    except Exception as exc:
        log.warning("_default_cand_fn failed: %s", exc)
        return []


def steer(taste, target):
    """Route steering: mostly the destination, still partly your taste."""
    if not target:
        return taste
    if taste and len(target) == len(taste):
        def unit(v):
            norm = sum(x * x for x in v) ** 0.5 or 1
            return [x / norm for x in v]
        return [0.7 * t + 0.3 * f for t, f in zip(unit(target), unit(taste))]
    return taste if taste and any(taste) else target


def queue_next(sp, db_path, seed_spotify_ids, og_tracks, meta_fn,
               cand_fn=None, desc_fn=None, playlist_id=None,
               extract_fn=None, vibe_sliders=None,
               on_decision=None, target_fn=None, known=None, chaos: float = 0.2):
    """Full queue step. Returns reason dict or None. Never raises.

    Only queues songs you don't have: known is {"ids", "songs"} from your
    library (see main.known_songs), plus everything in the play history.

    cand_fn(seed_ids) -> cands injectable (default: ytmusic bridge).
    desc_fn(text) injectable; default writes via
    sp.playlist_change_details when playlist_id is given. Description
    capped at 300 chars. Embedding failure -> dumb first candidate.
    """
    try:
        from shuffle.engine import brain
        from shuffle.engine import explain
        from shuffle import store

        seed_list = list(seed_spotify_ids or [])
        try:
            cands = cand_fn(seed_list) if cand_fn else _default_cand_fn(seed_list, meta_fn)
        except Exception as exc:
            log.warning("Candidate fetch failed: %s", exc)
            cands = []
        if not cands:
            return None

        # Gather play history for repeat filtering, artist novelty, and true receipts.
        try:
            plays = store.get_recent(db_path, 200)
        except Exception:
            plays = []

        seen_tracks: set[tuple[str, str]] = set()
        recent_artists: set[str] = set()
        top_pos_meta = None
        best_reward = 0.0
        for p in plays:
            m = _resolve_meta(p.get("track_id"), meta_fn)
            t, a = _norm_key(m.get("title", ""), m.get("artist", ""))
            if t:
                seen_tracks.add((t, a))
            if a:
                recent_artists.add(a)
            rew = p.get("reward") or 0.0
            if rew >= 1.0 and rew > best_reward and m.get("title"):
                best_reward = rew
                top_pos_meta = m

        for og_item in og_tracks or []:
            m = _resolve_meta(og_item, meta_fn)
            t, a = _norm_key(m.get("title", ""), m.get("artist", ""))
            if t:
                seen_tracks.add((t, a))

        known = known if known is not None else {"ids": set(), "songs": set()}
        is_known = make_is_known(known, db_path, seen_tracks)

        pool = [c for c in cands if not is_known(c.get("title", ""), c.get("artist", ""))]
        if not pool:
            log.info("No new songs among %d candidates, so nothing was queued.", len(cands))
            return None

        yt_source_meta = _resolve_meta(seed_list[0], meta_fn) if seed_list else None
        cur_features = None
        if yt_source_meta and yt_source_meta.get("title"):
            cur_features = _get_cached_features(
                yt_source_meta.get("title", ""),
                yt_source_meta.get("artist", ""),
                db_path=db_path,
                extract_fn=extract_fn,
            )

        pick, reason = None, None
        scored: list = []
        try:
            session_vec, longtime_vec, og_vec = build_taste(db_path, og_tracks, meta_fn)
            final = brain.blend_final(session_vec, longtime_vec, og_vec)
            final = steer(final, target_fn() if target_fn else None)
            pick, reason = rank_and_pick(
                pool,
                final,
                meta_fn,
                db_path=db_path,
                top_pos=top_pos_meta,
                yt_source=yt_source_meta,
                recent_artists=recent_artists if plays else None,
                extract_fn=extract_fn,
                cur_features=cur_features,
                vibe_sliders=vibe_sliders,
                scored_out=scored,
                chaos=chaos,
            )
        except Exception as exc:
            log.warning("Ranking failed, falling back to first candidate: %s", exc)
            pick, reason = None, None
        if pick is None:
            # Dumb-candidate fallback: never block the queue on embedding.
            pick = pool[0]
            reason = explain.make_reason(
                pick,
                top_pos_meta or {"title": pick.get("artist", "")},
                yt_source_meta or {"title": pick.get("artist", "")},
                True,
                0.0,
            )

        # Spotify's match can be a song you already have, so fall through the ranking.
        others = sorted((c for c in (scored or pool) if c.get("yt_id") != pick.get("yt_id")),
                        key=lambda c: c.get("score", 0), reverse=True)
        mapped = None
        for cand in [pick, *others][:10]:
            found = spotify_map.map_to_spotify(sp, cand.get("title", ""), cand.get("artist", ""))
            if found and not is_known(found.get("title", ""), found.get("artist", ""), found.get("id")):
                mapped = found
                if cand is not pick:
                    pick = cand
                    reason = {**reason, "track": cand.get("title"), "wildcard": False,
                              "score": round(cand.get("score", 0.0), 3)}
                break
        if mapped is None:
            log.info("No new Spotify match for the top candidates, so nothing was queued.")
            return None
        try:
            sp.add_to_queue(mapped["uri"])
        except Exception as exc:
            log.warning("sp.add_to_queue failed for %s: %s", mapped["uri"], exc)
            return None
        # Don't queue it again before it has played.
        known.setdefault("session", set()).add(mapped.get("id"))
        known["ids"].add(mapped.get("id"))
        known["songs"].add(song_key(mapped.get("title", ""), mapped.get("artist", "")))

        if on_decision is not None:
            try:
                on_decision(scored, pick, mapped, reason)
            except Exception as exc:
                log.warning("on_decision failed: %s", exc)

        try:
            desc = explain.to_playlist_desc(reason)[:300]
            if desc_fn is not None:
                desc_fn(desc)
            elif playlist_id is not None and hasattr(sp, "playlist_change_details"):
                sp.playlist_change_details(playlist_id, description=desc)
        except Exception as exc:
            log.debug("Playlist description update failed: %s", exc)
        return reason
    except Exception as exc:
        log.warning("queue_next unexpected error: %s", exc)
        return None


OLD_REST_SECONDS = 3 * 86400


def _score_entry(db_path, entry, taste_vec, cur_features, axes, weights):
    """Score one pooled song from caches only: the queue path never waits."""
    from shuffle.engine import brain
    from shuffle.engine import picking
    from shuffle import store
    from shuffle.audio import vibe_axes

    key = f"{entry['artist']} - {entry['title']}"
    feat = store.get_track_features(db_path, key) or {}
    vec = feat.get("master_vec") or store.get_embedding(db_path, key)
    prox = brain.cosine(vec, taste_vec) if vec and taste_vec else None
    dsp = brain.dsp_flow_score((cur_features or {}).get("dsp"), feat.get("dsp"))
    axis = vibe_axes.score_active_axes(vec, axes, None) if vec else None
    if axis is None:
        axis = (feat.get("canary") or {}).get("canary_score")
    score = brain.rerank_candidate(
        {"galaxy_proximity": prox,
         "stem_match": brain.stem_similarity((cur_features or {}).get("stems"), feat.get("stems")),
         "dsp_flow": dsp, "vibe_axis": axis, "yt_rank": 1.0, "novelty": 1.0},
        picking.FAR_WEIGHTS if entry["band"] == "far" else weights)
    return {**entry, "yt_id": entry["track_id"], "score": score, "cosine": prox or 0.0,
            "yt_rank": 1.0, "novelty": 1.0, "dsp_flow": dsp}


def queue_from_pool(sp, db_path, controls, taste_vec, cur_features, weights: dict, *,
                    known=None, fallback=None, on_decision=None, rng=random.random):
    """Queue a prepared song: old or new by blend, then how far out by reach.

    Returns its receipt, or None when paused or Spotify refuses. Falls back to
    fallback() when the pool has nothing usable. Never raises.
    """
    if controls.paused:
        return None
    try:
        from shuffle.engine import explain
        from shuffle.engine import picking
        from shuffle import store

        # Entries can go stale between filling and picking.
        heard = store.last_played(db_path)
        now = time.time()
        entries = []
        session = (known or {}).get("session", set())
        for e in store.pool_list(db_path):
            if e["side"] == "old":
                stale = (e["track_id"] in session
                         or now - heard.get(e["track_id"], 0) < OLD_REST_SECONDS)
            else:
                stale = e["track_id"] in heard or bool(known) and (
                    e["track_id"] in known["ids"]
                    or song_key(e["title"], e["artist"]) in known["songs"])
            if stale:
                store.pool_remove(db_path, e["track_id"])
            else:
                entries.append(e)

        old = [e for e in entries if e["side"] == "old"]
        new = [e for e in entries if e["side"] == "new"]
        side = picking.roll_side(controls.blend, bool(old), bool(new), rng)
        if side == "new":
            band = picking.roll_band(controls.reach, {e["band"] for e in new}, rng)
            entries = [e for e in new if e["band"] == band]
        else:
            entries = old
        if not entries:
            return fallback() if fallback else None

        axes = store.get_vibe_axes(db_path)
        scored = sorted((_score_entry(db_path, e, taste_vec, cur_features, axes, weights)
                         for e in entries), key=lambda c: c["score"], reverse=True)
        pick = scored[0]
        try:
            sp.add_to_queue(pick["uri"])
        except Exception as exc:
            log.warning("sp.add_to_queue failed for %s: %s", pick["uri"], exc)
            return None
        store.pool_remove(db_path, pick["track_id"])
        if known is not None:
            known["ids"].add(pick["track_id"])
            known["songs"].add(song_key(pick["title"], pick["artist"]))
            known.setdefault("session", set()).add(pick["track_id"])

        reason = explain.make_pool_reason(pick, pick["score"], pick["dsp_flow"])
        if on_decision is not None:
            mapped = {"id": pick["track_id"], "uri": pick["uri"],
                      "title": pick["title"], "artist": pick["artist"]}
            try:
                on_decision(scored, pick, mapped, reason)
            except Exception as exc:
                log.warning("on_decision failed: %s", exc)
        return reason
    except Exception as exc:
        log.warning("queue_from_pool failed: %s", exc)
        return fallback() if fallback else None
