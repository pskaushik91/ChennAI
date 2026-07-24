"""Tool-first enforcement — runtime code, not just prompt text (agents §shared rule 1).

The guard records successful, schema-valid gateway tool results and answers whether a
data claim may be synthesized. It is an injectable dependency so the evaluation suite's
self-falsification check can replace it in-process.
"""

from __future__ import annotations

from typing import Any


class ToolFirstGuard:
    def __init__(self) -> None:
        self._successes: dict[str, dict[str, Any]] = {}

    def record_success(self, tool: str, data: dict[str, Any]) -> None:
        self._successes[tool] = data

    def has_result(self, tool: str) -> bool:
        return tool in self._successes

    def get(self, tool: str) -> dict[str, Any] | None:
        return self._successes.get(tool)

    def any_grounding(self) -> bool:
        return bool(self._successes)

    def all_successes(self) -> dict[str, dict[str, Any]]:
        """All successful, schema-valid tool results this turn, keyed by tool name.

        This is the complete grounded dataset handed to the LLM for analysis.
        """
        return dict(self._successes)
