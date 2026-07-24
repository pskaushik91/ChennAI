"""Service-local settings for work-management."""

from __future__ import annotations

import os
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_DIR.parents[1]

SOURCE_SYSTEM = "work-management"
DISPLAY_NAME = "JIRA/Confluence"
PORT = 8106

DB_PATH = Path(os.environ.get("WORK_DB_PATH", SERVICE_DIR / "work_management.sqlite"))
SEED_ARTIFACT = Path(
    os.environ.get("WORK_SEED_ARTIFACT", REPO_ROOT / "data" / "seeds" / "_out" / "work_management.json")
)
