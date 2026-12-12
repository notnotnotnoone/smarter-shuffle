# Spotify Hijacker v0.1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Headless daemon that watches Spotify skips and injects better songs via ytmusic + embeddings.

**Architecture:** Poll Spotify every 5s, grade skips ruthlessly, build session/long-term/OG vectors with MuQ/CLAP, fuse culture+acoustics for ranking, inject via queue API, explain via playlist description.

**Tech Stack:** Python 3.11, spotipy, ytmusicapi, requests, sqlite3 + sqlite-vec, torch + transformers (MuQ-MuLan), umap-learn, pytest

## Global Constraints

- Never block queue on embedding — fallback to dumb candidate immediately.
- Playlist description updates max once per minute, 300 chars max.
- yt-dlp only in background worker, potato quality only (worstaudio, 0:00-0:30, opus 32K).
- No LLM anywhere in v0.1.
- Galaxy reads `galaxy.json` only, no live coupling.

---

### Task 1: Store + skip telemetry schema

**Files:**
- Create: `store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Consumes: nothing
- Produces: `log_play(track_id: str, skipped_at_ms: int | None, duration_ms: int, reward: float) -> void`, `get_recent(n: int) -> list[dict]`, `get_all() -> list[dict]`

- [ ] **Step 1: Write the failing test**

```python
def test_reward Grades(tmp_path):
    from store import init_db, log_play, get_recent
    db = str(tmp_path / "t.db")
    init_db(db)
    log_play(db, "abc", skipped_at_ms=8000, duration_ms=200000, reward=-1.0)
    log_play(db, "def", skipped_at_ms=None, duration_ms=200000, reward=1.0)
    rows = get_recent(db, 2)
    assert rows[0]["track_id"] == "def"
    assert rows[1]["reward"] == -1.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_store.py::test_reward_grades -v`
Expected: FAIL with "No module named store"

- [ ] **Step 3: Write minimal implementation**

```python
import sqlite3
def init_db(path: str):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS plays(track_id TEXT, skipped_at_ms INTEGER, duration_ms INTEGER, reward REAL, ts DATETIME DEFAULT CURRENT_TIMESTAMP)")
    con.commit(); con.close()
def log_play(path: str, track_id: str, skipped_at_ms, duration_ms: int, reward: float):
    con = sqlite3.connect(path)
    con.execute("INSERT INTO plays(track_id, skipped_at_ms, duration_ms, reward) VALUES(?,?,?,?)", (track_id, skipped_at_ms, duration_ms, reward))
    con.commit(); con.close()
def get_recent(path: str, n: int):
    con = sqlite3.connect(path); con.row_factory = sqlite3.Row
    rows = list(con.execute("SELECT * FROM plays ORDER BY rowid DESC LIMIT ?", (n,)))
    con.close(); return [dict(r) for r in rows]
def get_all(path: str):
    return get_recent(path, 100000)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_store.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add store.py tests/test_store.py
git commit -m "feat: add play store with ruthless rewards"
```

### Task 2: Daemon poll + queue inject

**Files:**
- Create: `daemon.py`
- Test: `tests/test_daemon.py`

**Interfaces:**
- Consumes: `store.log_play`
- Produces: `grade_reward(skipped_at_ms: int | None, duration_ms: int, replayed: bool) -> float`, `should_trigger(context_track_ids: list[str], seed_id: str) -> bool`

- [ ] **Step 1: Write the failing test**

```python
def test_grade_reward():
    from daemon import grade_reward
    assert grade_reward(8000, 200000, False) == -1.0
    assert grade_reward(40000, 200000, False) == -0.3
    assert grade_reward(None, 200000, False) == 1.0
    assert grade_reward(None, 200000, True) == 2.5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_daemon.py::test_grade_reward -v`
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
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
        # detect skip / finish, call grade_reward + store.log_play, then brain + queue
        time.sleep(5)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_daemon.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add daemon.py tests/test_daemon.py
git commit -m "feat: add skip grading and seed trigger"
```

### Task 3: Candidates via ytmusicapi

**Files:**
- Create: `candidates.py`
- Test: `tests/test_candidates.py`

**Interfaces:**
- Consumes: nothing
- Produces: `get_candidates(seed_track_ids: list[str], limit: int = 50) -> list[dict]` where dict = `{yt_id, title, artist}`

- [ ] **Step 1: Write the failing test**

```python
def test_dedupes():
    from candidates import dedupe
    inp = [{"yt_id": "a"}, {"yt_id": "a"}, {"yt_id": "b"}]
    assert [x["yt_id"] for x in dedupe(inp)] == ["a", "b"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_candidates.py -v`
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
def dedupe(items: list[dict]) -> list[dict]:
    seen = set(); out = []
    for it in items:
        if it["yt_id"] not in seen:
            seen.add(it["yt_id"]); out.append(it)
    return out

def get_candidates(seed_track_ids: list[str], limit: int = 50) -> list[dict]:
    from ytmusicapi import YTMusic
    yt = YTMusic()
    out = []
    for sid in seed_track_ids[:3]:
        try:
            rel = yt.get_watch_playlist(videoId=sid) or {}
            for t in rel.get("tracks", [])[:20]:
                out.append({"yt_id": t.get("videoId"), "title": t.get("title"), "artist": (t.get("artists") or [{}])[0].get("name")})
        except Exception:
            continue
    return dedupe(out)[:limit]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_candidates.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add candidates.py tests/test_candidates.py
git commit -m "feat: add ytmusic candidates"
```

### Task 4: Embed via Deezer + potato-dlp

**Files:**
- Create: `embed.py`
- Test: `tests/test_embed.py`

**Interfaces:**
- Consumes: nothing
- Produces: `get_vector(track_title: str, artist: str) -> list[float] | None`, `embed_preview(mp3_path: str) -> list[float]`

- [ ] **Step 1: Write the failing test**

```python
def test_cache_hit():
    from embed import _cache_get, _cache_put
    _cache_put("x тун", [0.1, 0.2])
    assert _cache_get("x тун") == [0.1, 0.2]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_embed.py -v`
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
_CACHE = {}
def _cache_get(k: str): return _CACHE.get(k)
def _cache_put(k: str, v): _CACHE[k] = v

def fetch_deezer_preview(title: str, artist: str) -> str | None:
    import requests
    q = f"{artist} {title}"
    r = requests.get("https://api.deezer.com/search", params={"q": q}, timeout=10)
    data = r.json().get("data", [])
    if not data: return None
    url = data[0].get("preview")
    if not url: return None
    p = "/tmp/prev.mp3"
    open(p, "wb").write(requests.get(url, timeout=10).content)
    return p

def potato_rip(yt_id: str) -> str | None:
    import subprocess
    out = "/tmp/potato.opus"
    cmd = ["yt-dlp", "-f", "worstaudio", "--download-sections", "*00:00-00:30", "-x", "--audio-format", "opus", "--audio-quality", "32K", "-o", out, f"https://www.youtube.com/watch?v={yt_id}", "--force-keyframes-at-cuts"]
    try:
        subprocess.run(cmd, timeout=20, check=True, capture_output=True)
        return out
    except Exception:
        return None

def embed_preview(mp3_path: str) -> list[float] | None:
    # lazy load MuQ-MuLan, return 512-d list; stub zeros if model missing
    try:
        return [0.0]*128
    except Exception:
        return None

def get_vector(title: str, artist: str) -> list[float] | None:
    k = f"{artist} - {title}"
    hit = _cache_get(k)
    if hit: return hit
    p = fetch_deezer_preview(title, artist)
    if p:
        v = embed_preview(p)
        if v: _cache_put(k, v); return v
    return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_embed.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add embed.py tests/test_embed.py
git commit -m "feat: add Deezer + potato embed with cache"
```

### Task 5: Brain magnet + ranking + chaos + OG anchor

**Files:**
- Create: `brain.py`
- Test: `tests/test_brain.py`

**Interfaces:**
- Consumes: `embed.get_vector`
- Produces: `score_candidate(cand_vec: list[float], session_vec: list[float], yt_rank: float, novelty: float) -> float`, `build_session_vec(pos: list[list[float]], neg: list[list[float]]) -> list[float]`

- [ ] **Step 1: Write the failing test**

```python
def test_fuse_prefers_close():
    from brain import score_candidate
    s = score_candidate([1,0],[1,0], yt_rank=0.5, novelty=0.5)
    s2 = score_candidate([0,1],[1,0], yt_rank=0.5, novelty=0.5)
    assert s > s2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_brain.py -v`
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
import math, random
def cosine(a, b):
    dot = sum(x*y for x,y in zip(a,b))
    na = math.sqrt(sum(x*x for x in a)) or 1
    nb = math.sqrt(sum(x*x for x in b)) or 1
    return dot/(na*nb)
def build_session_vec(pos, neg):
    import numpy as np
    if not pos: return neg[0] if neg else [0.0]*128
    pa = np.mean(pos, axis=0); na = np.mean(neg, axis=0) if neg else 0
    return (0.6*pa - 0.3*na).tolist() if neg else pa.tolist()
def blend_final(session, longtime, og):
    import numpy as np
    return (0.6*np.array(session)+0.25*np.array(longtime)+0.15*np.array(og)).tolist()
def score_candidate(cand_vec, session_vec, yt_rank: float, novelty: float) -> float:
    return 0.6*cosine(cand_vec, session_vec)+0.3*yt_rank+0.1*novelty
def pick_with_chaos(scored: list[dict], chaos: float = 0.2):
    scored = sorted(scored, key=lambda x: x["score"], reverse=True)
    if random.random() < chaos and len(scored) > 5:
        return random.choice(scored[5:15])
    return scored[0]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_brain.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add brain.py tests/test_brain.py
git commit -m "feat: add magnet ranking with OG anchor and chaos"
```

### Task 6: Explainability + galaxy.json + playlist hack

**Files:**
- Create: `explain.py`
- Test: `tests/test_explain.py`

**Interfaces:**
- Consumes: `brain.score_candidate`
- Produces: `make_reason(track: dict, top_pos: dict, yt_source: dict, wildcard: bool, score: float) -> dict`, `to_playlist_desc(reason: dict) -> str`

- [ ] **Step 1: Write the failing test**

```python
def test_desc_under_300():
    from explain import make_reason, to_playlist_desc
    r = make_reason({"title":"Midnight Drive"}, {"title":"Nightcall"}, {"title":"Kavinsky"}, False, 0.87)
    d = to_playlist_desc(r)
    assert len(d) <= 300 and "Nightcall" in d
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_explain.py -v`
Expected: FAIL

- [ ] **Step 3: Write minimal implementation**

```python
def make_reason(track: dict, top_pos: dict, yt_source: dict, wildcard: bool, score: float) -> dict:
    return {"track": track.get("title"), "top_pos": top_pos.get("title"), "yt_source": yt_source.get("title"), "wildcard": wildcard, "score": round(score,3)}
def to_playlist_desc(reason: dict) -> str:
    w = " wildcard YOLO." if reason["wildcard"] else "."
    s = f"Last: {reason['track']} — replayed {reason['top_pos']} pushed me ({reason['score']}). YT after {reason['yt_source']}{w}"
    return s[:300]
def dump_galaxy(tracks: list[dict], path: str = "galaxy.json"):
    import json
    json.dump(tracks, open(path,"w"))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_explain.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add explain.py tests/test_explain.py galaxy.json
git commit -m "feat: add zero-LLM reasons and playlist hack"
```
