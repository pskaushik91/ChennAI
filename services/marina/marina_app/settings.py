"""Service-local settings for marina."""

from __future__ import annotations

import os
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_DIR.parents[1]

SOURCE_SYSTEM = "marina"
DISPLAY_NAME = "Marina Data"
PORT = 8104

DB_PATH = Path(os.environ.get("MARINA_DB_PATH", SERVICE_DIR / "marina.sqlite"))
SEED_ARTIFACT = Path(
    os.environ.get("MARINA_SEED_ARTIFACT", REPO_ROOT / "data" / "seeds" / "_out" / "marina.json")
)
# Phase 4 (WS1): the FX mid-rate series marina serves via /api/v1/fx/rates.
FX_SEED_ARTIFACT = Path(
    os.environ.get("MARINA_FX_SEED_ARTIFACT", REPO_ROOT / "data" / "seeds" / "_out" / "fx_rates.json")
)
