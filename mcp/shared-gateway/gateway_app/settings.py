"""Gateway settings: upstream service base URLs (from env) and port."""

from __future__ import annotations

import os

PORT = 8300

# Upstream service base URLs (loopback dev defaults; overridable via env).
MADRISK_BASE_URL = os.environ.get("MADRISK_BASE_URL", "http://127.0.0.1:8101")
STRESS_BASE_URL = os.environ.get("STRESS_BASE_URL", "http://127.0.0.1:8102")
LIMMON_BASE_URL = os.environ.get("LIMMON_BASE_URL", "http://127.0.0.1:8103")
MARINA_BASE_URL = os.environ.get("MARINA_BASE_URL", "http://127.0.0.1:8104")
ATLAS_BASE_URL = os.environ.get("ATLAS_BASE_URL", "http://127.0.0.1:8105")
WORK_BASE_URL = os.environ.get("WORK_BASE_URL", "http://127.0.0.1:8106")

UPSTREAM_TIMEOUT_SECONDS = float(os.environ.get("GATEWAY_UPSTREAM_TIMEOUT", "10"))
