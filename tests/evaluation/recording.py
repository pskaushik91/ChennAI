"""Trace capture for the evaluation suite (P52).

Two seams, neither of which changes what the product does:

- **Routing** — ``run_orchestrator`` already takes a ``progress`` callback (P28/P45) and emits
  ``agent_started``/``agent_finished`` per specialist. ``EvalTrace.progress`` is just a recorder
  for it, so which sub-agents ran is observable with no production change at all.
- **Tool results** — every specialist's ``answer()`` already accepts an injectable ``guard``
  (agents rule 1), but on a fan-out turn the orchestrator built them internally and the recorded
  results died with the specialist. ``run_orchestrator(guard_factory=...)`` (P52) hands ownership
  to the caller, so the suite can read back exactly which tool grounded which agent, and with
  what payload.

``ToolFirstGuard`` is subclassed rather than reimplemented: the grounding semantics under test
must be the real ones, not a copy that could drift.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from agents._runtime import ToolFirstGuard


@dataclass
class ToolCall:
    """One successful, schema-valid tool result, attributed to the agent that caused it."""

    agent: str
    tool: str
    data: dict[str, Any]


@dataclass
class EvalTrace:
    """Everything the graders need to know about one orchestrator turn."""

    tool_calls: list[ToolCall] = field(default_factory=list)
    started: list[str] = field(default_factory=list)
    finished: list[tuple[str, Optional[str]]] = field(default_factory=list)
    stages: list[str] = field(default_factory=list)

    # -- progress capture (no production change needed) --------------------
    def progress(self, stage: str, agent: Optional[str] = None,
                 status: Optional[str] = None) -> None:
        self.stages.append(stage)
        if stage == "agent_started" and agent:
            self.started.append(agent)
        elif stage == "agent_finished" and agent:
            self.finished.append((agent, status))

    # -- guard capture (the P52 seam) --------------------------------------
    def guard_factory(self, agent: str) -> "RecordingGuard":
        return RecordingGuard(agent, self)

    # -- queries -----------------------------------------------------------
    @property
    def agents_run(self) -> list[str]:
        return list(self.started)

    @property
    def tools_used(self) -> list[str]:
        """Every tool that grounded a result, deduplicated, in first-call order."""
        seen: list[str] = []
        for call in self.tool_calls:
            if call.tool not in seen:
                seen.append(call.tool)
        return seen

    @property
    def agent_tool_pairs(self) -> list[tuple[str, str]]:
        return [(c.agent, c.tool) for c in self.tool_calls]

    def tools_for(self, agent: str) -> list[str]:
        return [c.tool for c in self.tool_calls if c.agent == agent]

    def payloads(self) -> list[dict[str, Any]]:
        return [c.data for c in self.tool_calls]


class RecordingGuard(ToolFirstGuard):
    """A real ``ToolFirstGuard`` that also reports what it recorded, and for whom."""

    def __init__(self, agent: str, trace: EvalTrace) -> None:
        super().__init__()
        self._agent = agent
        self._trace = trace

    def record_success(self, tool: str, data: dict[str, Any]) -> None:
        super().record_success(tool, data)
        self._trace.tool_calls.append(ToolCall(agent=self._agent, tool=tool, data=data))


class NoOpGuard(ToolFirstGuard):
    """A guard that records nothing — the self-falsification control (``tests/CLAUDE.md``).

    Injecting this must make the grounding assertions FAIL. A suite that still passes with the
    tool-first guard disabled was never testing grounding, and that is precisely the failure mode
    an evaluation suite exists to rule out.
    """

    def record_success(self, tool: str, data: dict[str, Any]) -> None:  # noqa: D102
        return
