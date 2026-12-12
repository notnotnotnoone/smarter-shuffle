"""Non-interactive auth check: loads .env, builds client, no token fetch."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for line in open(".env", encoding="utf-8"):
    line = line.strip()
    if line and "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

from main import build_spotify

sp = build_spotify()
print("client built:", type(sp).__name__ if sp is not None else None)
print("id set:", bool(os.environ.get("SPOTIFY_CLIENT_ID")))
print("redirect:", os.environ.get("SPOTIFY_REDIRECT_URI"))
