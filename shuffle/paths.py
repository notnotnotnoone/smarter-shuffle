"""Where things live on disk. Secrets and local data stay at the project root."""

import os

PACKAGE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(PACKAGE)

ENV = os.path.join(ROOT, ".env")
CONFIG = os.path.join(ROOT, "config.yaml")
DB = os.path.join(ROOT, "store.db")
TOKEN_CACHE = os.path.join(ROOT, ".cache")
FRONTEND = os.path.join(ROOT, "frontend")
DIST = os.path.join(FRONTEND, "dist")
FONTS = os.path.join(FRONTEND, "public", "fonts")
SETUP_PAGE = os.path.join(PACKAGE, "web", "setup_page")
