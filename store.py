import json
import sqlite3
from typing import Any


def init_db(path: str):
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE IF NOT EXISTS plays("
        "track_id TEXT, skipped_at_ms INTEGER, duration_ms INTEGER, "
        "reward REAL, ts DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS tracks("
        "track_id TEXT PRIMARY KEY, "
        "title TEXT, "
        "artist TEXT, "
        "master_vec TEXT, "
        "audio_vec TEXT, "
        "text_vec TEXT, "
        "stem_vecs TEXT, "
        "dsp_json TEXT, "
        "critic_json TEXT, "
        "canary_json TEXT, "
        "coords_3d TEXT, "
        "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS vibe_axes("
        "name TEXT PRIMARY KEY, "
        "pos_ids TEXT, "
        "neg_ids TEXT, "
        "vector TEXT, "
        "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
    )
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


def _dumps(val: Any) -> str | None:
    if val is None:
        return None
    return json.dumps(val)


def _loads(raw: str | None) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _decode_track_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    return {
        "track_id": d["track_id"],
        "title": d.get("title") or "",
        "artist": d.get("artist") or "",
        "master_vec": _loads(d.get("master_vec")),
        "audio_vec": _loads(d.get("audio_vec")),
        "text_vec": _loads(d.get("text_vec")),
        "stem_vecs": _loads(d.get("stem_vecs")),
        "dsp": _loads(d.get("dsp_json")),
        "critic": _loads(d.get("critic_json")),
        "tiktok_canary": _loads(d.get("canary_json")),
        "coords_3d": _loads(d.get("coords_3d")),
        "updated_at": d.get("updated_at"),
    }


def upsert_track_features(
    path: str,
    track_id: str,
    title: str = "",
    artist: str = "",
    master_vec: list[float] | None = None,
    audio_vec: list[float] | None = None,
    text_vec: list[float] | None = None,
    stem_vecs: dict[str, list[float]] | None = None,
    dsp: dict[str, Any] | None = None,
    critic: dict[str, Any] | None = None,
    tiktok_canary: dict[str, Any] | None = None,
    coords_3d: list[float] | None = None,
):
    init_db(path)
    con = sqlite3.connect(path)
    con.execute(
        """
        INSERT INTO tracks(
            track_id, title, artist, master_vec, audio_vec, text_vec,
            stem_vecs, dsp_json, critic_json, canary_json, coords_3d, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(track_id) DO UPDATE SET
            title = COALESCE(NULLIF(excluded.title, ''), tracks.title),
            artist = COALESCE(NULLIF(excluded.artist, ''), tracks.artist),
            master_vec = COALESCE(excluded.master_vec, tracks.master_vec),
            audio_vec = COALESCE(excluded.audio_vec, tracks.audio_vec),
            text_vec = COALESCE(excluded.text_vec, tracks.text_vec),
            stem_vecs = COALESCE(excluded.stem_vecs, tracks.stem_vecs),
            dsp_json = COALESCE(excluded.dsp_json, tracks.dsp_json),
            critic_json = COALESCE(excluded.critic_json, tracks.critic_json),
            canary_json = COALESCE(excluded.canary_json, tracks.canary_json),
            coords_3d = COALESCE(excluded.coords_3d, tracks.coords_3d),
            updated_at = CURRENT_TIMESTAMP
        """,
        (
            track_id,
            title,
            artist,
            _dumps(master_vec),
            _dumps(audio_vec),
            _dumps(text_vec),
            _dumps(stem_vecs),
            _dumps(dsp),
            _dumps(critic),
            _dumps(tiktok_canary),
            _dumps(coords_3d),
        ),
    )
    con.commit()
    con.close()


def get_track_features(path: str, track_id: str) -> dict[str, Any] | None:
    init_db(path)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT * FROM tracks WHERE track_id = ?", (track_id,)).fetchone()
    con.close()
    return _decode_track_row(row) if row else None


def get_all_tracks(path: str) -> list[dict[str, Any]]:
    init_db(path)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    rows = list(con.execute("SELECT * FROM tracks ORDER BY updated_at DESC"))
    con.close()
    return [_decode_track_row(r) for r in rows]


def save_vibe_axis(
    path: str,
    name: str,
    vector: list[float],
    pos_ids: list[str] | None = None,
    neg_ids: list[str] | None = None,
):
    init_db(path)
    con = sqlite3.connect(path)
    con.execute(
        """
        INSERT INTO vibe_axes(name, pos_ids, neg_ids, vector, updated_at)
        VALUES(?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(name) DO UPDATE SET
            pos_ids = excluded.pos_ids,
            neg_ids = excluded.neg_ids,
            vector = excluded.vector,
            updated_at = CURRENT_TIMESTAMP
        """,
        (name, _dumps(pos_ids or []), _dumps(neg_ids or []), _dumps(vector)),
    )
    con.commit()
    con.close()


def get_vibe_axis(path: str, name: str) -> dict[str, Any] | None:
    init_db(path)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    row = con.execute("SELECT * FROM vibe_axes WHERE name = ?", (name,)).fetchone()
    con.close()
    if not row:
        return None
    d = dict(row)
    return {
        "name": d["name"],
        "pos_ids": _loads(d.get("pos_ids")) or [],
        "neg_ids": _loads(d.get("neg_ids")) or [],
        "vector": _loads(d.get("vector")) or [],
    }


def list_vibe_axes(path: str) -> list[dict[str, Any]]:
    init_db(path)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    rows = list(con.execute("SELECT * FROM vibe_axes ORDER BY name ASC"))
    con.close()
    return [
        {
            "name": dict(r)["name"],
            "pos_ids": _loads(dict(r).get("pos_ids")) or [],
            "neg_ids": _loads(dict(r).get("neg_ids")) or [],
            "vector": _loads(dict(r).get("vector")) or [],
        }
        for r in rows
    ]
