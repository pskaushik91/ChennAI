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
    """One SSE progress event from the streaming chat endpoint (P28, revised by P45).

    Stages: classifying → resolving_entities → agent_started/agent_finished (one pair per
    specialist) → synthesizing (cross-domain only) → final. Because specialists run in
    **parallel** (P45), the agent_started/agent_finished pairs interleave arbitrarily and
    their relative order carries no meaning.

    Guaranteed: ``classifying`` is first; ``final`` is last and its data payload is the
    complete ChatResponse; every ``agent_finished(X)`` follows its ``agent_started(X)``;
    ``synthesizing``, when present, follows every ``agent_finished``.
    """

    stage: str = Field(
        ...,
        description=(
            "classifying | resolving_entities | agent_started | agent_finished | "
            "synthesizing | final."
        ),
    )
    agent: Optional[str] = Field(
        None, description="Specialist name for agent_started/agent_finished events."
    )
    status: Optional[str] = Field(
        None,
        description="Specialist outcome on agent_finished: OK | PARTIAL | FAILED | REFUSED.",
    )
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


class ConversationDeleteResponse(BaseModel):
    """Result of DELETE /api/v1/conversations/{conversation_id} (P49).

    ``deleted`` reports that the purge RAN, not that anything was found: an id the server never
    saw is ``deleted=True, nodes_removed=0``, never an error. That is what keeps the endpoint
    idempotent and safe for the UI to call fire-and-forget after it has already dropped the
    conversation locally. ``deleted=False`` means the store itself was unavailable or failed.
    """

    conversation_id: str
    deleted: bool
    nodes_removed: int = 0
    correlation_id: str
