import json
import sqlite3


def init_db(path: str):
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE IF NOT EXISTS plays("
        "track_id TEXT, skipped_at_ms INTEGER, duration_ms INTEGER, "
        "reward REAL, ts DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS embeddings("
        "cache_key TEXT PRIMARY KEY, vector TEXT NOT NULL, "
        "ts DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS track_features("
        "cache_key TEXT PRIMARY KEY, master_vec TEXT, stems TEXT, "
        "dsp TEXT, critic TEXT, canary TEXT, ts DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS vibe_axes("
        "name TEXT PRIMARY KEY, axis_vec TEXT NOT NULL, "
        "pos_seeds TEXT, neg_seeds TEXT, ts DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
    con.execute("CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value TEXT)")
    con.execute(
        "CREATE TABLE IF NOT EXISTS pool("
        "track_id TEXT PRIMARY KEY, side TEXT, band TEXT, title TEXT, artist TEXT, "
        "uri TEXT, via TEXT, born_plays INTEGER, created REAL)"
    )
    con.commit()
    con.close()


POOL_COLUMNS = ("track_id", "side", "band", "title", "artist", "uri", "via",
                "born_plays", "created")


def pool_add(path: str, entry: dict) -> bool:
    """False if that track is already pooled."""
    con = sqlite3.connect(path)
    cur = con.execute(
        f"INSERT OR IGNORE INTO pool({', '.join(POOL_COLUMNS)}) "
        f"VALUES({', '.join('?' * len(POOL_COLUMNS))})",
        [entry[c] for c in POOL_COLUMNS],
    )
    con.commit()
    con.close()
    return cur.rowcount == 1


def pool_list(path: str) -> list[dict]:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute("SELECT * FROM pool ORDER BY rowid")]
    con.close()
    return rows


def pool_remove(path: str, track_id: str) -> None:
    con = sqlite3.connect(path)
    con.execute("DELETE FROM pool WHERE track_id = ?", (track_id,))
    con.commit()
    con.close()


def play_count(path: str) -> int:
    con = sqlite3.connect(path)
    n = con.execute("SELECT COUNT(*) FROM plays").fetchone()[0]
    con.close()
    return n


def get_setting(path: str, name: str) -> str | None:
    con = sqlite3.connect(path)
    row = con.execute("SELECT value FROM settings WHERE name = ?", (name,)).fetchone()
    con.close()
    return row[0] if row else None


def set_setting(path: str, name: str, value: str) -> None:
    con = sqlite3.connect(path)
    con.execute("INSERT OR REPLACE INTO settings(name, value) VALUES(?,?)", (name, value))
    con.commit()
    con.close()


def log_play(path: str, track_id: str, skipped_at_ms, duration_ms: int, reward: float):
    con = sqlite3.connect(path)
    con.execute(
        "INSERT INTO plays(track_id, skipped_at_ms, duration_ms, reward) VALUES(?,?,?,?)",
        (track_id, skipped_at_ms, duration_ms, reward),
    )
    con.commit()
    con.close()


def get_recent(path: str, n: int):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    rows = list(con.execute("SELECT * FROM plays ORDER BY rowid DESC LIMIT ?", (n,)))
    con.close()
    return [dict(r) for r in rows]


def get_all(path: str):
    return get_recent(path, 100000)


def last_played(path: str) -> dict[str, float]:
    """track_id -> when it was last heard here, in epoch seconds."""
    con = sqlite3.connect(path)
    rows = con.execute(
        "SELECT track_id, CAST(strftime('%s', MAX(ts)) AS INTEGER) FROM plays GROUP BY track_id"
    ).fetchall()
    con.close()
    return {tid: float(ts) for tid, ts in rows if tid and ts is not None}


def get_embedding(path: str, cache_key: str) -> list[float] | None:
    try:
        con = sqlite3.connect(path)
        row = con.execute(
            "SELECT vector FROM embeddings WHERE cache_key = ?", (cache_key,)
        ).fetchone()
        con.close()
        if not row:
            return None
        vec = json.loads(row[0])
        return vec if isinstance(vec, list) else None
    except Exception:
        return None


def put_embedding(path: str, cache_key: str, vector: list[float]) -> None:
    try:
        con = sqlite3.connect(path)
        con.execute(
            "CREATE TABLE IF NOT EXISTS embeddings("
            "cache_key TEXT PRIMARY KEY, vector TEXT NOT NULL, "
            "ts DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        con.execute(
            "INSERT OR REPLACE INTO embeddings(cache_key, vector, ts) "
            "VALUES(?, ?, CURRENT_TIMESTAMP)",
            (cache_key, json.dumps(vector)),
        )
        con.commit()
        con.close()
    except Exception:
        pass


def get_track_features(path: str, cache_key: str) -> dict | None:
    try:
        con = sqlite3.connect(path)
        row = con.execute(
            "SELECT master_vec, stems, dsp, critic, canary FROM track_features WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
        con.close()
        if not row:
            return None
        return {
            "master_vec": json.loads(row[0]) if row[0] else None,
            "stems": json.loads(row[1]) if row[1] else None,
            "dsp": json.loads(row[2]) if row[2] else None,
            "critic": json.loads(row[3]) if row[3] else None,
            "canary": json.loads(row[4]) if row[4] else None,
        }
    except Exception:
        return None


def put_track_features(path: str, cache_key: str, features: dict) -> None:
    try:
        con = sqlite3.connect(path)
        con.execute(
            "CREATE TABLE IF NOT EXISTS track_features("
            "cache_key TEXT PRIMARY KEY, master_vec TEXT, stems TEXT, "
            "dsp TEXT, critic TEXT, canary TEXT, ts DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        master_vec = features.get("master_vec")
        con.execute(
            "INSERT OR REPLACE INTO track_features("
            "cache_key, master_vec, stems, dsp, critic, canary, ts) "
            "VALUES(?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
            (
                cache_key,
                json.dumps(master_vec) if master_vec is not None else None,
                json.dumps(features.get("stems")) if features.get("stems") else None,
                json.dumps(features.get("dsp")) if features.get("dsp") else None,
                json.dumps(features.get("critic")) if features.get("critic") else None,
                json.dumps(features.get("canary")) if features.get("canary") else None,
            ),
        )
        # Keep the lightweight embeddings table in sync when master_vec is present.
        if master_vec is not None:
            con.execute(
                "CREATE TABLE IF NOT EXISTS embeddings("
                "cache_key TEXT PRIMARY KEY, vector TEXT NOT NULL, "
                "ts DATETIME DEFAULT CURRENT_TIMESTAMP)"
            )
            con.execute(
                "INSERT OR REPLACE INTO embeddings(cache_key, vector, ts) "
                "VALUES(?, ?, CURRENT_TIMESTAMP)",
                (cache_key, json.dumps(master_vec)),
            )
        con.commit()
        con.close()
    except Exception:
        pass


def put_vibe_axis(path: str, name: str, axis_vec: list[float], pos_seeds=None, neg_seeds=None) -> None:
    try:
        con = sqlite3.connect(path)
        con.execute(
            "CREATE TABLE IF NOT EXISTS vibe_axes("
            "name TEXT PRIMARY KEY, axis_vec TEXT NOT NULL, "
            "pos_seeds TEXT, neg_seeds TEXT, ts DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        con.execute(
            "INSERT OR REPLACE INTO vibe_axes(name, axis_vec, pos_seeds, neg_seeds, ts) "
            "VALUES(?, ?, ?, ?, CURRENT_TIMESTAMP)",
            (
                name,
                json.dumps(axis_vec),
                json.dumps(pos_seeds or []),
                json.dumps(neg_seeds or []),
            ),
        )
        con.commit()
        con.close()
    except Exception:
        pass


def get_vibe_axes(path: str) -> dict[str, list[float]]:
    try:
        con = sqlite3.connect(path)
        rows = con.execute("SELECT name, axis_vec FROM vibe_axes").fetchall()
        con.close()
        out: dict[str, list[float]] = {}
        for name, raw in rows:
            vec = json.loads(raw)
            if isinstance(vec, list):
                out[name] = vec
        return out
    except Exception:
        return {}


def drop_stub_features(path: str) -> None:
    """Forget the 128-d random stand-ins cached while no audio model was installed."""
    con = sqlite3.connect(path)
    for table, column in (("track_features", "master_vec"), ("embeddings", "vector")):
        rows = con.execute(f"SELECT cache_key, {column} FROM {table}").fetchall()
        stubs = [(k,) for k, raw in rows if raw and len(json.loads(raw)) == 128]
        con.executemany(f"DELETE FROM {table} WHERE cache_key = ?", stubs)
    con.commit()
    con.close()
