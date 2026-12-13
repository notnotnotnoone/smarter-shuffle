"""Analyze a playlist up front so the recommender and galaxy start warm.

    python scripts/backfill.py                 # your seed playlist from .env
    python scripts/backfill.py --playlist ID

Runs locally or on Modal depending on `runtime:` in config.yaml.
"""

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import galaxy
import main as main_mod
import runtime_client
from config import load_config


def fetch_tracks(sp, playlist_id: str, limit: int) -> list[dict]:
    out: list[dict] = []
    res = sp.playlist_items(playlist_id, limit=min(limit, 100)) or {}
    for item in res.get("items", []):
        track = item.get("track") if isinstance(item, dict) else None
        if not track or not track.get("id"):
            continue
        artists = track.get("artists") or []
        out.append({
            "id": track["id"],
            "title": track.get("name", ""),
            "artist": artists[0].get("name", "") if artists else "",
        })
    return out[:limit]


def backfill(tracks: list[dict], db_path: str = "store.db",
             galaxy_path: str = "galaxy.json", cfg=None) -> int:
    """Extract features for each track and rebuild galaxy.json. Returns tracks mapped."""
    cfg = cfg or load_config()
    mapped = []
    for i, t in enumerate(tracks, 1):
        print(f"[{i}/{len(tracks)}] {t['artist']} - {t['title']}")
        try:
            features = runtime_client.extract_track(
                t["title"], t["artist"], db_path=db_path, cfg=cfg)
        except Exception as exc:
            print(f"  skipped: {exc}")
            continue
        vec = (features or {}).get("master_vec")
        if vec:
            mapped.append({"id": t["id"], "title": t["title"],
                           "artist": t["artist"], "vector": vec})
    galaxy.dump_vectors(mapped, galaxy_path, model_path="umap_model.pkl")
    return len(mapped)


def main():
    os.chdir(ROOT)
    main_mod._load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--playlist", default=os.environ.get("SEED_PLAYLIST_ID", ""))
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    if not args.playlist:
        sys.exit("No playlist. Pass --playlist ID or set SEED_PLAYLIST_ID in .env.")
    sp = main_mod.build_spotify()
    if sp is None:
        sys.exit("Spotify is not configured. Run: python setup_modal.py")
    tracks = fetch_tracks(sp, args.playlist, args.limit)
    print(f"Backfill done: {backfill(tracks)}/{len(tracks)} tracks in galaxy.json")


if __name__ == "__main__":
    main()
