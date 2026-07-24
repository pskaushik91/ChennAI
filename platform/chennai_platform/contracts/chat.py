"""Chat API contract between interfaces/api and interfaces/analyst-ui (contracts §8)."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .envelope import DataQuality


class ChatTurn(BaseModel):
    role: str = Field(..., description="'user' | 'assistant'.")
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    history: Optional[list[ChatTurn]] = None
    # Phase 3 (P29): per-agent model selection, request-scoped (never persisted server-side).
    # The allowlist is enforced at the API boundary so the contract stays transport-neutral.
    agent_models: Optional[dict[str, str]] = Field(
        None,
        description="Agent name → model override for this request (orchestrator + specialists).",
    )


class ChatProgressEvent(BaseModel):
    """One SSE progress event from the streaming chat endpoint (P28).

    Stages fire in order: classifying → resolving_entities → agent_running (one per
    specialist, with ``agent`` set) → synthesizing (cross-domain only) → final. The
    ``final`` event's data payload is the complete ChatResponse.
    """

    stage: str = Field(
        ..., description="classifying | resolving_entities | agent_running | synthesizing | final."
    )
    agent: Optional[str] = Field(None, description="Specialist name for agent_running events.")
    correlation_id: Optional[str] = None


class ProvenanceItem(BaseModel):
    """Per-claim provenance surfaced to the UI."""

    text: Optional[str] = None
    source_system: str
    tool: str
    as_of_date: str
    data_quality: DataQuality


class ErrorState(BaseModel):
    code: str
    message: str


class ChatResponse(BaseModel):
    message_markdown: str
    provenance: list[ProvenanceItem] = Field(default_factory=list)
    source_systems: list[str] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    as_of_date: Optional[str] = None
    data_quality: Optional[DataQuality] = None
    correlation_id: str
    severity: Optional[str] = Field(
        None,
        description="Highest risk flag across grounded figures: OK | WARNING | BREACH (or null).",
    )
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    error_state: Optional[ErrorState] = None
