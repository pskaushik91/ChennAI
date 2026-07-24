"""Service-local settings for stress-analyzer."""

from __future__ import annotations

import os
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVICE_DIR.parents[1]

SOURCE_SYSTEM = "stress-analyzer"
DISPLAY_NAME = "Stress Analyzer"
PORT = 8102

DB_PATH = Path(os.environ.get("STRESS_DB_PATH", SERVICE_DIR / "stress_analyzer.sqlite"))
SEED_ARTIFACT = Path(
    os.environ.get("STRESS_SEED_ARTIFACT", REPO_ROOT / "data" / "seeds" / "_out" / "stress_analyzer.json")
)
