"""A standing pool of ready-to-queue songs, kept full off the queue path.

Every entry is already checked against what you have, matched on Spotify and
analysed, so picking one at a track change is instant.
"""

import logging
import threading
import time

from shuffle.engine import old_songs
from shuffle.engine import pipeline
from shuffle.music import sources
from shuffle.music import spotify_map
from shuffle import store

log = logging.getLogger(__name__)

STALE_SECONDS = 24 * 3600
NEAR_STALE_PLAYS = 2
REFRESH_SECONDS = 120


def prune(db_path: str, now: float) -> int:
    plays = store.play_count(db_path)
    dropped = 0
    for e in store.pool_list(db_path):
        if e["band"] == "near":
            stale = plays - e["born_plays"] >= NEAR_STALE_PLAYS
        else:
            stale = False
        if stale or now - e["created"] > STALE_SECONDS:
            store.pool_remove(db_path, e["track_id"])
            dropped += 1
    return dropped


class Filler:
    def __init__(self, sp, db_path, cfg, known: dict, *, extract_fn=None, meta_fn=None,
                 near_fn=sources.near, mid_fn=sources.mid, far_fn=sources.far,
                 old_fn=old_songs.choose_old, map_fn=spotify_map.map_to_spotify,
                 now_fn=time.time):
        self.sp, self.db_path, self.cfg, self.known = sp, db_path, cfg, known
        self.extract_fn, self.meta_fn = extract_fn, meta_fn
        self.near_fn, self.mid_fn, self.far_fn = near_fn, mid_fn, far_fn
        self.old_fn, self.map_fn, self.now_fn = old_fn, map_fn, now_fn
        self._metas: dict = {}
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None

    def _played_songs(self) -> set:
        """Song keys of recent plays, so another version of one counts as known."""
        if not self.meta_fn:
            return set()
        keys = set()
        for p in store.get_recent(self.db_path, 200):
            tid = p.get("track_id")
            if tid not in self._metas:
                meta = pipeline._resolve_meta(tid, self.meta_fn)
                if not meta.get("title"):
                    continue
                self._metas[tid] = meta
            meta = self._metas[tid]
            keys.add(pipeline.song_key(meta["title"], meta.get("artist", "")))
        return keys

    def _sources(self, band: str, seed: dict) -> list[dict]:
        cfg = self.cfg
        if band == "near":
            return self.near_fn(seed["title"], seed["artist"]) if cfg.use_ytmusic else []
        fn = self.mid_fn if band == "mid" else self.far_fn
        if cfg.use_lastfm:
            return fn(seed["artist"])
        return fn(seed["artist"], api_key="") if cfg.use_deezer else []

    def _warm(self, title: str, artist: str):
        """Analyse now, so ranking later only reads caches."""
        pipeline._get_cached_features(title, artist, db_path=self.db_path,
                                      extract_fn=self.extract_fn)
        return pipeline._get_cached_vector(title, artist, db_path=self.db_path,
                                           extract_fn=self.extract_fn)

    def _add(self, entry: dict) -> bool:
        return store.pool_add(self.db_path, {
            **entry, "born_plays": store.play_count(self.db_path), "created": self.now_fn()})

    def fill_once(self, seed: dict, taste_vec, session_ids: set, recent_artists: set) -> dict:
        added = {"near": 0, "mid": 0, "far": 0, "old": 0}
        try:
            prune(self.db_path, self.now_fn())
            entries = store.pool_list(self.db_path)
            is_known = pipeline.make_is_known(self.known, self.db_path, self._played_songs())
            taken = {e["artist"].strip().lower() for e in entries}
            taken |= {a.strip().lower() for a in recent_artists}
            have = {band: sum(e["band"] == band for e in entries) for band in added}
        except Exception as exc:
            log.warning("Pool refresh failed: %s", exc)
            return added

        for band in ("near", "mid", "far"):
            deficit = getattr(self.cfg, f"pool_size_{band}") - have[band]
            if deficit <= 0 or not seed.get("artist"):
                continue
            try:
                for c in self._sources(band, seed):
                    if added[band] >= deficit or self._stop.is_set():
                        break
                    artist = c["artist"].strip().lower()
                    if artist in taken or is_known(c["title"], c["artist"]):
                        continue
                    hit = self.map_fn(self.sp, c["title"], c["artist"])
                    if not hit or is_known(hit["title"], hit["artist"], hit["id"]):
                        continue
                    self._warm(c["title"], c["artist"])
                    if self._add({"track_id": hit["id"], "side": "new", "band": band,
                                  "title": c["title"], "artist": c["artist"],
                                  "uri": hit["uri"], "via": c["via"]}):
                        added[band] += 1
                        taken.add(artist)
            except Exception as exc:
                log.warning("Filling the %s band failed: %s", band, exc)

        deficit = self.cfg.pool_size_old - have["old"]
        if deficit > 0:
            try:
                picks = self.old_fn(
                    self.known.get("library") or [], store.last_played(self.db_path),
                    session_ids | self.known.get("session", set()), self.now_fn(), n=deficit * 3,
                    # Sampling is what costs analysis time, so scale it to the gap.
                    sample=min(24, deficit * 3), vec_fn=self._warm, taste_vec=taste_vec)
                for song in picks:
                    if added["old"] >= deficit:
                        break
                    artist = song["artist"].strip().lower()
                    if artist in taken:
                        continue
                    self._warm(song["title"], song["artist"])
                    if self._add({"track_id": song["id"], "side": "old", "band": "old",
                                  "title": song["title"], "artist": song["artist"],
                                  "uri": song["uri"], "via": song["via"]}):
                        added["old"] += 1
                        taken.add(artist)
            except Exception as exc:
                log.warning("Filling old songs failed: %s", exc)
        return added

    def start(self, get_context) -> None:
        def loop():
            while not self._stop.is_set():
                self._wake.wait(REFRESH_SECONDS)
                self._wake.clear()
                if self._stop.is_set():
                    break
                try:
                    context = get_context()
                    if context:
                        log.debug("Pool filled: %s", self.fill_once(**context))
                except Exception as exc:
                    log.warning("Pool filler failed: %s", exc)

        self._stop.clear()
        self._wake.set()
        self._thread = threading.Thread(target=loop, name="pool-filler", daemon=True)
        self._thread.start()

    def kick(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)
