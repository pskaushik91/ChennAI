"""Service-local settings for marina.

Ports, file names and their env overrides (`{PREFIX}_DB_PATH`, `{PREFIX}_SEED_ARTIFACT`) live in
`config/services.toml`, read on demand through `chennai_platform.shared.settings` (P66) — never at
import, so an override set before a connection is opened is honoured.
"""

from __future__ import annotations

from pathlib import Path

from chennai_platform.shared.settings import service_db_path, service_seed_artifact

SOURCE_SYSTEM = "marina"
PROCESS = "marina"  # this simulator's entry in config/services.toml


def db_path() -> Path:
    return service_db_path(PROCESS)


def seed_artifact() -> Path:
    return service_seed_artifact(PROCESS)


def fx_seed_artifact() -> Path:
    """Phase 4 (WS1): the FX mid-rate series served via /api/v1/fx/rates."""
    return service_seed_artifact(PROCESS, "fx")
