"""Agent Canvas contract: what the API serves about each agent, and the edits saved against it.

``GET /api/v1/agents`` returns an ``AgentCanvasResponse`` describing the orchestrator, the six
specialists and the grounding evaluator with any saved edits (P80); ``PUT``/``DELETE`` save and
reset them (P81), the history routes list and revert revisions (P82), and a chat answer produced under saved edits carries an ``AgentConfigStamp``.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class PromptOverride(BaseModel):
    """A sparse replacement of an agent's editable prompt sections."""

    sections: dict[str, str] = Field(
        default_factory=dict, description="Section id → replacement text (only changed sections)."
    )
    extra_instructions: list[str] = Field(
        default_factory=list,
        description="Instructions added to the agent's constraints (specialists only).",
    )


class AgentOverride(BaseModel):
    """Saved edits for one agent. Every absent field means "follow the code default"."""

    model: Optional[str] = Field(None, description="Model replacing the default, or null.")
    prompt: Optional[PromptOverride] = None
    max_iters: Optional[int] = Field(None, description="Max tool iterations (specialists, 1–8).")
    enabled: Optional[bool] = Field(None, description="False switches the agent off.")


class AgentConfigDocument(BaseModel):
    """The whole saved configuration at one revision."""

    agents: dict[str, AgentOverride] = Field(
        default_factory=dict,
        description="Agent name ('orchestrator', a specialist, 'evaluator') → its saved edits.",
    )


class PromptSection(BaseModel):
    """One named part of an agent's system prompt, as the code defines it."""

    id: str
    label: str
    text: str = Field(..., description="The code default text of this section.")
    editable: bool
    max_chars: int = Field(..., description="Longest replacement the API accepts.")


class ToolInfo(BaseModel):
    """A tool an agent may call. Shown read-only: tool scope is fixed by the platform."""

    name: str
    kind: Literal["gateway", "runtime", "knowledge"]
    source_system: Optional[str] = None
    description: Optional[str] = Field(None, description="First sentence of the tool's description.")


class AgentNode(BaseModel):
    """One node of the agent hierarchy, with its code defaults and any saved edits."""

    name: str = Field(..., description="Wire name: 'orchestrator', a specialist, or 'evaluator'.")
    label: str
    kind: Literal["orchestrator", "specialist", "evaluator"]
    purpose: str
    default_model: Optional[str] = Field(
        None, description="The model the agent runs on with no edits, or null when unconfigured."
    )
    model_editable: bool
    prompt_sections: list[PromptSection]
    locked_rules: list[str] = Field(..., description="Rule lines always applied; never editable.")
    max_extra_instructions: int
    max_extra_instruction_chars: int = Field(0, description="Longest added instruction accepted.")
    tools: list[ToolInfo]
    keywords: list[str]
    max_iters: Optional[int] = Field(None, description="The code default data-loop bound.")
    max_iters_limit: Optional[int] = Field(
        None, description="Highest max tool iterations a saved edit may set (from 1); null = not editable."
    )
    enabled_editable: bool = Field(False, description="Whether this agent may be switched off.")
    timeout_seconds: Optional[float] = None
    override: Optional[AgentOverride] = Field(None, description="Saved edits for this node.")
    modified: bool = False


class AgentCanvasResponse(BaseModel):
    """GET /api/v1/agents — the agent hierarchy for the Agent Canvas."""

    revision: int = Field(..., description="Saved-configuration revision; 0 when nothing saved.")
    writable: bool
    store_available: bool
    selectable_models: list[str]
    nodes: list[AgentNode] = Field(
        ..., description="Orchestrator, the specialists in roster order, then the evaluator."
    )
    adjusted_agents: list[str] = Field(
        default_factory=list,
        description="After a revert: agents whose old edits no longer fit and were trimmed.",
    )
    correlation_id: str


class AgentConfigUpdate(BaseModel):
    """PUT /api/v1/agents/{agent} — REPLACES that agent's whole override. Empty resets it."""

    expected_revision: int = Field(..., description="The revision this edit was based on.")
    override: AgentOverride


class AgentConfigStamp(BaseModel):
    """On a chat answer produced while saved agent edits applied to it (P81)."""

    revision: int
    edited_agents: list[str] = Field(
        default_factory=list, description="Agents with saved edits that took part in this answer."
    )
    evaluator_disabled: bool = False


class RevisionInfo(BaseModel):
    """One saved revision of the agent configuration (Phase 3, P82). There is no author: the
    platform has no authentication."""

    revision: int
    created_at: str = Field(..., description="UTC, ISO 8601, seconds.")
    action: Literal["save", "reset", "reset_all", "revert"]
    agents_changed: list[str] = Field(default_factory=list)


class AgentConfigHistoryResponse(BaseModel):
    """GET /api/v1/agents/history — newest first, at most 50."""

    current_revision: int
    revisions: list[RevisionInfo]
    correlation_id: str


class AgentConfigRevisionResponse(BaseModel):
    """GET /api/v1/agents/history/{revision} — one revision and the configuration it saved."""

    info: RevisionInfo
    document: AgentConfigDocument
    correlation_id: str


class AgentConfigRevertRequest(BaseModel):
    """POST /api/v1/agents/revert — save revision ``revision``'s configuration as a new revision."""

    revision: int = Field(..., ge=1)
    expected_revision: int = Field(..., description="The revision this revert was based on.")
