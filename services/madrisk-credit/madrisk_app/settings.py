"""Service-local settings (paths via env; git-ignored SQLite)."""

from __future__ import annotations

import os
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_DIR.parents[1]

SOURCE_SYSTEM = "madrisk-credit"
DISPLAY_NAME = "MadRisk Credit"
PORT = 8101

DB_PATH = Path(os.environ.get("MADRISK_DB_PATH", SERVICE_DIR / "madrisk_credit.sqlite"))
SEED_ARTIFACT = Path(
    os.environ.get(
        "MADRISK_SEED_ARTIFACT", REPO_ROOT / "data" / "seeds" / "_out" / "madrisk_credit.json"
    )
)
