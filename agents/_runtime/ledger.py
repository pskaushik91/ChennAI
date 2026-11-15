"""The tool-call ledger — what the runtime ACTUALLY invoked, recorded as it happens (P58).

This is the evidence behind the user-facing grounding audit, so its one rule is that nothing in it
is authored by a model. Every record is written by the code that made the call, from the arguments
it passed; an LLM never reports its own tool use here. A model that can fabricate an answer can
equally fabricate the tool list that "proves" it, which would make the audit a hallucination
surface rather than a check on one.

Completeness matters as much as honesty. ``ChatResponse.tools_used`` is derived from claims, so it
silently omits every call that grounded nothing — a resolution, a calculation, an Atlatica lookup,
a failed fetch. The ledger records all of them, successes and failures alike, in call order.
"""

from __future__ import annotations

from chennai_platform.contracts import ToolCallRecord

from .gateway import ToolInvocation
from .tools import RuntimeTool

#: Tools the runtime synthesizes rather than fetching through the gateway (``tools.py``).
RUNTIME_TOOLS = frozenset(RuntimeTool)


def classify_kind(tool: str) -> str:
    """Which family a tool name belongs to: gateway data, runtime synthetic, or Atlatica."""
    if tool in RUNTIME_TOOLS:
        return "runtime"
    if tool.startswith("atlatica"):
        return "knowledge"
    return "gateway"


def record_from_invocation(agent: str, inv: ToolInvocation) -> ToolCallRecord:
    """Map one gateway/runtime invocation onto its contract shape."""
    return ToolCallRecord(
        agent=agent,
        tool=inv.tool,
        kind=classify_kind(inv.tool),
        arguments=inv.arguments or {},
        ok=inv.ok,
        error_code=inv.error_code,
        duration_ms=inv.duration_ms,
    )


def records_for(agent: str, invocations: list[ToolInvocation]) -> list[ToolCallRecord]:
    """The ledger for one agent, in call order."""
    return [record_from_invocation(agent, inv) for inv in invocations]
