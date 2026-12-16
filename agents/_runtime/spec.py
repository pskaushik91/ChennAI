"""What a specialist IS, as data the harness consumes (T4.4): ``AgentSpec`` and the result types.

Its own module so the harness, narration and result assembly can all depend on it without
depending on each other.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

from chennai_platform.contracts import AgentStatus, Claim

from .gateway import ToolInvocation
from .guard import ToolFirstGuard

DEFAULT_ROW_LIST_KEYS: Final = ("items", "snapshots", "rows")
# The highest data-loop bound a saved Agent Canvas edit may set (P83); the lowest is 1.
MAX_ITERS_LIMIT: Final = 8


@dataclass(frozen=True)
class BuiltResult:
    status: AgentStatus
    claims: list[Claim] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


# claim_builder(grounded: {tool_name: data}) -> (claims, warnings), for ONE round of results.
ClaimBuilder = Callable[[dict[str, dict]], tuple[list[Claim], list[str]]]
# result_builder(guard, invocations, spec) -> BuiltResult; None on a spec means build_standard_result.
ResultBuilder = Callable[[ToolFirstGuard, list[ToolInvocation], "AgentSpec"], BuiltResult]


@dataclass(frozen=True)
class AgentSpec:
    """Everything that makes a specialist itself. The harness supplies no domain default."""

    name: str
    system_prompt: str
    gateway_tool_names: tuple[str, ...]
    data_tools: tuple[str, ...]              # the tools whose results ground claims
    nudge: str                               # appended to every limitation: what CAN be asked
    source_display: str                      # this agent's system, for the resolution-failure text
    narration_system: str
    capability_message: str                  # a conversational turn with no text of its own
    calculator_field_hint: str               # the row fields the calculator's description cites
    failure_label: Callable[[str], str]      # tool name -> its system's label (BUG-5)
    claim_builder: ClaimBuilder | None = None
    result_builder: ResultBuilder | None = None   # None -> build_standard_result
    # Response keys holding the PRIMARY row collection for the calculator, in preference order.
    # `products` is deliberately absent: it is a breakdown nested inside one record.
    row_list_keys: tuple[str, ...] = DEFAULT_ROW_LIST_KEYS
    max_iters: int = 5                       # a saved edit may set 1..MAX_ITERS_LIMIT (P83)
    # claims -> the result's risk flag. Domain-supplied (the harness knows no thresholds); None
    # leaves ``AgentResult.severity`` unset.
    severity: Callable[[list[Claim]], str | None] | None = None
    # A successful tool result -> what the guard records and the model sees, e.g. with a
    # code-computed flag added per row (domain-supplied; None passes the result through).
    annotate: Callable[[Any], Any] | None = None
    # The prompt as editable parts (Agent Canvas): section id -> its default text, the rule lines
    # that are never editable, and (sections, extra instructions) -> a full system prompt. Generic
    # by design: the harness may not import the domain persona that fills them.
    prompt_sections: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    locked_rules: tuple[str, ...] = ()
    compose: Callable[[Mapping[str, str], Sequence[str]], str] | None = None
