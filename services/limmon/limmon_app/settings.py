"""Service-local settings for lms."""

from __future__ import annotations

import os
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_DIR.parents[1]

SOURCE_SYSTEM = "lms"
DISPLAY_NAME = "LimMon"
PORT = 8103

DB_PATH = Path(os.environ.get("LIMMON_DB_PATH", SERVICE_DIR / "lms.sqlite"))
SEED_ARTIFACT = Path(
    os.environ.get("LIMMON_SEED_ARTIFACT", REPO_ROOT / "data" / "seeds" / "_out" / "lms.json")
)
