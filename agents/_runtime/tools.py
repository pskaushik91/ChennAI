"""Names of the agent runtime's synthetic tools (refactor plan T1.3; P66).

They live in the harness, not in ``agents.domain``, because the harness dispatches them and may not
import from the domain layer above it (tests/structure/test_layering.py). ``agents.domain.tool_names``
re-exports this enum beside the gateway and knowledge tool names, so callers have one import.
T4.4 moves the synthetic tools' descriptors and handlers into this module too.
"""

from __future__ import annotations

from enum import StrEnum


class RuntimeTool(StrEnum):
    RESOLVE = "resolve_counterparty"
    CALCULATE = "calculate"
