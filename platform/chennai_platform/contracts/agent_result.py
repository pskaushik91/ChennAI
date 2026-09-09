"""Agent-result schema — per-claim provenance is mandatory (contracts §6, root rule 4)."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .envelope import DataQuality
from .evaluation import EvaluationVerdict, ToolCallRecord


class AgentStatus(str, Enum):
    OK = "OK"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    REFUSED = "REFUSED"


class AgentConsulted(BaseModel):
    """A specialist the orchestrator ran this turn, and how it ended (P58).

    Recorded explicitly rather than derived from the ledger: a REFUSED or timed-out specialist
    makes no tool calls, so ``distinct(tool_calls[].agent)`` would under-report the fan-out.
    """

    agent: str
    status: AgentStatus


class Claim(BaseModel):
    """A single grounded assertion with its provenance. Never LLM training knowledge."""

    text: str
    value: Optional[float] = Field(None, description="Numeric value in USD or % where applicable.")
    unit: Optional[str] = Field(None, description="e.g. 'USD', '%'.")
    source_system: str
    tool: str
    as_of_date: str
    data_quality: DataQuality


class AgentResult(BaseModel):
    """Structured output every agent returns. Free-text-only results are invalid."""

    agent: str
    status: AgentStatus
    claims: list[Claim] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    correlation_id: str
    narrative: Optional[str] = Field(
        None, description="Optional LLM narration of the claims; must not add ungrounded facts."
    )
    # P58 — the grounding audit. All three are additive and default-empty, so a result built
    # before this existed still validates.
    tool_calls: list[ToolCallRecord] = Field(
        default_factory=list,
        description="Every tool this turn actually invoked, in order, with its arguments.",
    )
    agents_consulted: list[AgentConsulted] = Field(
        default_factory=list,
        description="Specialists the orchestrator ran, including ones that made no tool call.",
    )
    evaluation: Optional[EvaluationVerdict] = Field(
        None, description="Independent grounding verdict. Advisory: never alters the answer."
    )
