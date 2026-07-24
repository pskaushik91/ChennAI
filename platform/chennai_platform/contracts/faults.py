"""Fault-injection hook contract (decision P17).

Every simulator honors an ``X-Fault`` request header ONLY when the debug env flag
``CHENNAI_FAULTS`` is set (default off). This drives failure scenarios F1 (unavailable)
and F4 (malformed/schema-invalid upstream) deterministically without polluting seed data.
"""

from __future__ import annotations

import os

FAULT_HEADER = "X-Fault"
FAULT_ENV_FLAG = "CHENNAI_FAULTS"

FAULT_UNAVAILABLE = "unavailable"  # -> HTTP 503 (F1)
FAULT_MALFORMED = "malformed"      # -> deliberately schema-invalid 200 body (F4)


def faults_enabled() -> bool:
    """True when the debug fault hook is active (env flag set to a truthy value)."""
    return os.environ.get(FAULT_ENV_FLAG, "").strip().lower() in {"1", "true", "yes", "on"}
