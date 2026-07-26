"""Tool-first enforcement — runtime code, not just prompt text (agents §shared rule 1).

The guard records successful, schema-valid gateway tool results and answers whether a
data claim may be synthesized. It is an injectable dependency so the evaluation suite's
self-falsification check can replace it in-process.
"""

from __future__ import annotations

from typing import Any


class ToolFirstGuard:
    """Records successful tool results and gates data-claim synthesis.

    A tool may be called SEVERAL times in one turn — that is how a trend question is answered,
    once per reporting date (P41). Every result is therefore retained in call order; keying by
    tool name alone would silently drop all but the last date.
    """

    def __init__(self) -> None:
        self._successes: dict[str, list[dict[str, Any]]] = {}

    def record_success(self, tool: str, data: dict[str, Any]) -> None:
        self._successes.setdefault(tool, []).append(data)

    def has_result(self, tool: str) -> bool:
        return tool in self._successes

    def get(self, tool: str) -> dict[str, Any] | None:
        """The MOST RECENT result for ``tool`` (the single-answer path)."""
        results = self._successes.get(tool)
        return results[-1] if results else None

    def get_all(self, tool: str) -> list[dict[str, Any]]:
        """Every result recorded for ``tool`` this turn, in call order (the trend path)."""
        return list(self._successes.get(tool, []))

    def any_grounding(self) -> bool:
        return bool(self._successes)

    def all_successes(self) -> dict[str, Any]:
        """All successful, schema-valid tool results this turn, keyed by tool name.

        This is the complete grounded dataset handed to the LLM for analysis. A tool called once
        maps to its single result (the long-standing shape); a tool called several times maps to
        the list of results so the model can see every date it asked for.
        """
        return {
            tool: (results[0] if len(results) == 1 else list(results))
            for tool, results in self._successes.items()
        }
