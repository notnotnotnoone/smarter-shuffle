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
