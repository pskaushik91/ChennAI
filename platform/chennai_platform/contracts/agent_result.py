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


class ClaimMetric(str, Enum):
    """The facts code compares across systems (F5). Grows only when a new comparison needs one."""

    NSE = "nse"                        # MadRisk Credit net settlement exposure, USD
    LIMIT_UTILIZED = "limit_utilized"  # LimMon ENTITY-level utilized amount, USD


class ClaimFact(BaseModel):
    """The structured fact a claim asserts, so code compares figures without parsing prose (P72).

    ``value`` is the figure ``metric`` names, which is not always ``Claim.value``: a LimMon ENTITY
    row's ``Claim.value`` is its utilization % (what severity reads), while its fact is the
    utilized USD amount.
    """

    entity_id: str = Field(..., description="Canonical counterparty_id the figure belongs to.")
    entity_name: Optional[str] = Field(None, description="Display name, for messages only.")
    metric: ClaimMetric
    value: float
    unit: str = "USD"


class Claim(BaseModel):
    """A single grounded assertion with its provenance. Never LLM training knowledge."""

    text: str
    value: Optional[float] = Field(None, description="Numeric value in USD or % where applicable.")
    unit: Optional[str] = Field(None, description="e.g. 'USD', '%'.")
    source_system: str
    tool: str
    as_of_date: str
    data_quality: DataQuality
    # P72 — additive and default-empty, so a claim built before these existed still validates.
    fact: Optional[ClaimFact] = Field(
        None, description="The structured fact behind this claim, for code-side comparison (F5)."
    )
    date_labelled: bool = Field(
        False, description="True when ``text`` already states ``as_of_date`` (set by the builder)."
    )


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
    severity: Optional[str] = Field(
        None,
        description=("Worst utilization flag (OK/WARNING/BREACH) over the latest date's % claims, "
                     "computed in code by the agent layer where the thresholds live (P73)."),
    )
    evaluation: Optional[EvaluationVerdict] = Field(
        None, description="Independent grounding verdict. Advisory: never alters the answer."
    )
