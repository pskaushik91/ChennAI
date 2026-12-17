"""Chat API contract between interfaces/api and interfaces/analyst-ui (contracts §8)."""

from __future__ import annotations

from enum import StrEnum
from typing import Optional

from pydantic import BaseModel, Field

from .agent_config import AgentConfigStamp
from .agent_result import AgentConsulted
from .envelope import DataQuality
from .evaluation import EvaluationVerdict, ToolCallRecord


class ChatTurn(BaseModel):
    role: str = Field(..., description="'user' | 'assistant'.")
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    history: Optional[list[ChatTurn]] = None
    # P29: per-agent model selection for one request. The UI no longer sends it — model choice is
    # saved server-side in the Agent Canvas (P81) — but tests and scripts still do, and it wins over
    # a saved choice. The allowlist is enforced at the API boundary.
    agent_models: Optional[dict[str, str]] = Field(
        None,
        description="Agent name → model override for this request (orchestrator + specialists).",
    )


class Stage(StrEnum):
    """The SSE progress vocabulary (P28/P45/P58), typed in the contract since T7.4 (P75).

    Values are the exact strings on the wire. The orchestrator emits every stage but ``final``,
    which the API emits once the answer is ready.
    """

    CLASSIFYING = "classifying"
    RESOLVING_ENTITIES = "resolving_entities"
    AGENT_STARTED = "agent_started"
    AGENT_FINISHED = "agent_finished"
    SYNTHESIZING = "synthesizing"
    EVALUATING = "evaluating"
    FINAL = "final"


class ChatProgressEvent(BaseModel):
    """One SSE progress event from the streaming chat endpoint (P28, revised by P45).

    Stages: classifying → resolving_entities → agent_started/agent_finished (one pair per
    specialist) → synthesizing (cross-domain only) → final. Because specialists run in
    **parallel** (P45), the agent_started/agent_finished pairs interleave arbitrarily and
    their relative order carries no meaning.

    Guaranteed: ``classifying`` is first; ``final`` is last and its data payload is the
    complete ChatResponse; every ``agent_finished(X)`` follows its ``agent_started(X)``;
    ``synthesizing``, when present, follows every ``agent_finished``; ``evaluating`` (P58),
    when present, is the last stage before ``final``.
    """

    stage: Stage  # no Field description: it would wrap the $ref and duplicate the TS type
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


class ModelCost(BaseModel):
    """What one model's calls have cost in a conversation (P86)."""

    model: str
    usd: float = Field(..., ge=0, description="Provider-reported USD cost of this model's calls.")
    calls: int = Field(..., ge=0)


class ConversationCost(BaseModel):
    """The running API cost of one conversation: every LLM call, the grounding evaluator included,
    as the provider billed it (P86). Kept server-side, so a stopped turn still counts."""

    total_usd: float = Field(..., ge=0)
    complete: bool = Field(
        ..., description="False when any call's cost was not reported (e.g. cancelled in flight)."
    )
    by_model: list[ModelCost] = Field(default_factory=list)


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
    # P58 — the grounding audit behind the clickable provenance section. `tools_used` above stays
    # claim-derived ("tools that grounded a claim"); `tool_calls` is the complete honest ledger,
    # including calls that minted no claim (resolution, calculation) and calls that failed.
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    agents_consulted: list[AgentConsulted] = Field(default_factory=list)
    evaluation: Optional[EvaluationVerdict] = Field(
        None,
        description="Independent grounding verdict, or null when the evaluator is not configured.",
    )
    agent_config: Optional[AgentConfigStamp] = Field(
        None, description="Saved agent edits this answer ran under, or null when none applied."
    )
    conversation_cost: Optional[ConversationCost] = Field(
        None, description="Running API cost of this conversation, or null when unavailable (P86)."
    )


class ModelsResponse(BaseModel):
    """What models are in play for this deployment (P59).

    Lets a client name the independent evaluator without hard-coding a model name in source
    (root §4). The UI's Models pane that read it was replaced by the Agent Canvas (P81), which
    reads ``GET /api/v1/agents`` instead; this route stays for scripts. No key or endpoint here.
    """

    selectable: list[str] = Field(
        default_factory=list, description="Models the user may pick per agent (ALLOWED_MODELS)."
    )
    evaluator_enabled: bool = False
    evaluator_model: Optional[str] = Field(
        None, description="The independent grounding evaluator's model, or null when unconfigured."
    )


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
