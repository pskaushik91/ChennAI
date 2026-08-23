"""Agent-result schema — per-claim provenance is mandatory (contracts §6, root rule 4)."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .envelope import DataQuality


class AgentStatus(str, Enum):
    OK = "OK"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    REFUSED = "REFUSED"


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
