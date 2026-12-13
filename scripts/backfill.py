"""Day-1 library backfill CLI: local or Modal batch extraction + galaxy.json build."""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import analyzer
import config as cfg_mod
import galaxy
import main as main_mod
import store


def backfill_tracks(
    tracks: list[dict],
    db_path: str = "store.db",
    galaxy_path: str = "galaxy.json",
    umap_path: str = "umap_model.pkl",
    config_path: str = "config.yaml",
    force: bool = False,
) -> list[dict]:
    """Analyze a list of {id/track_id, title, artist} dicts and rebuild galaxy.json."""
    cfg = cfg_mod.load_config(config_path)
    store.init_db(db_path)

    for idx, t in enumerate(tracks, 1):
        tid = t.get("track_id") or t.get("id")
        title = t.get("title", "")
        artist = t.get("artist", "")
        if not tid or not title:
            continue
        print(f"[{idx}/{len(tracks)}] Analyzing {artist} - {title}...")
        analyzer.analyze_track(
            track_id=tid,
            title=title,
            artist=artist,
            db_path=db_path,
            cfg=cfg,
            yt_id=t.get("yt_id"),
            umap_path=None,  # Fit UMAP at the end across all backfilled tracks
            force=force,
        )

    all_rows = [r for r in store.get_all_tracks(db_path) if r.get("master_vec")]
    coords = galaxy.fit_and_save_galaxy(all_rows, galaxy_path=galaxy_path, umap_path=umap_path)
    for entry in coords:
        store.upsert_track_features(
            db_path,
            track_id=entry["id"],
            coords_3d=[entry["x"], entry["y"], entry["z"]],
        )
    print(f"Backfill complete: {len(coords)} tracks written to {galaxy_path}")
    return coords


def _fetch_spotify_tracks(playlist_id: str | None, limit: int) -> list[dict]:
    sp = main_mod.build_spotify()
    if sp is None:
        raise RuntimeError("Spotify credentials not configured in environment.")
    out: list[dict] = []
    if playlist_id:
        res = sp.playlist_items(playlist_id, limit=min(limit, 100)) or {}
    else:
        res = sp.current_user_saved_tracks(limit=min(limit, 50)) or {}

    for it in res.get("items", []):
        tr = it.get("track") if isinstance(it, dict) else None
        if not tr or not tr.get("id"):
            continue
        arts = tr.get("artists") or []
        artist = arts[0].get("name", "") if arts and isinstance(arts[0], dict) else ""
        out.append({"track_id": tr["id"], "title": tr.get("name", ""), "artist": artist})
    return out[:limit]


def main():
    parser = argparse.ArgumentParser(description="Backfill Spotify library into store.db + galaxy.json")
    parser.add_argument("--playlist", default="", help="Spotify playlist ID (default: Liked Songs)")
    parser.add_argument("--input-json", default="", help="Optional JSON file of [{track_id, title, artist}]")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--db", default="store.db")
    parser.add_argument("--galaxy", default="galaxy.json")
    parser.add_argument("--umap", default="umap_model.pkl")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.input_json and os.path.exists(args.input_json):
        with open(args.input_json, "r", encoding="utf-8") as f:
            tracks = json.load(f)
    else:
        tracks = _fetch_spotify_tracks(args.playlist or None, args.limit)

    backfill_tracks(
        tracks,
        db_path=args.db,
        galaxy_path=args.galaxy,
        umap_path=args.umap,
        config_path=args.config,
        force=args.force,
    )


if __name__ == "__main__":
    main()
