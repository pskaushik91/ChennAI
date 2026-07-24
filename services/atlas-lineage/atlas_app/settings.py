"""Service-local settings for atlas-lineage."""

from __future__ import annotations

import os
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_DIR.parents[1]

SOURCE_SYSTEM = "atlas-lineage"
DISPLAY_NAME = "Atlas/Lineage"
PORT = 8105

DB_PATH = Path(os.environ.get("ATLAS_DB_PATH", SERVICE_DIR / "atlas_lineage.sqlite"))
SEED_ARTIFACT = Path(
    os.environ.get("ATLAS_SEED_ARTIFACT", REPO_ROOT / "data" / "seeds" / "_out" / "atlas_lineage.json")
)
