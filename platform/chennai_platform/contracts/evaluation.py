"""Grounding-audit contracts: the tool-call ledger and the evaluator verdict (P58).

Two shapes cross component boundaries here, and they are deliberately different in kind:

- ``ToolCallRecord`` is the **code-recorded** ledger of what the runtime actually invoked. It is
  assembled from real invocations, never self-reported by a model — an LLM that can fabricate an
  answer can equally fabricate the tool list that "proves" it, which would make the audit itself a
  hallucination surface.
- ``EvaluationVerdict`` is the **judgement** of an independent evaluator model reading that ledger.
  It is display-only: it never edits the answer, ``data_quality``, ``severity`` or ``limitations``.
  Grounding stays code-computed (root rules 3-4, P14/P23, P47).
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ToolCallRecord(BaseModel):
    """One tool invocation the runtime actually made, with the arguments it was given.

    ``kind`` separates the three families the runtime can call: ``gateway`` (the MCP tools),
    ``runtime`` (the synthetic ``resolve_counterparty`` / ``calculate`` tools) and ``knowledge``
    (the Atlatica retrieval calls, whether LLM-invoked or code-side).
    """

    agent: str = Field(..., description="'orchestrator' or the specialist that made the call.")
    tool: str
    kind: Literal["gateway", "runtime", "knowledge"] = "gateway"
    arguments: dict[str, Any] = Field(default_factory=dict)
    ok: bool
    error_code: Optional[str] = None
    duration_ms: Optional[float] = None


class EvaluationCheck(BaseModel):
    """One named grounding check the evaluator applied, with its outcome."""

    name: str
    passed: bool
    detail: str


class EvaluationStatus(str, Enum):
    GROUNDED = "GROUNDED"
    PARTIALLY_GROUNDED = "PARTIALLY_GROUNDED"
    UNGROUNDED = "UNGROUNDED"
    #: Nothing to ground — a greeting, a capability question, or an ambiguity clarification.
    NOT_APPLICABLE = "NOT_APPLICABLE"
    #: The evaluator could not run or its reply could not be parsed. Never blocks the answer.
    UNAVAILABLE = "UNAVAILABLE"


class EvaluationVerdict(BaseModel):
    """The independent evaluator's read of one turn. Advisory and display-only.

    ``model`` names the model that produced this verdict, and is the one model name in the system
    that IS user-visible (P59): the whole point of an independent check is that the reader can see
    it was independent, which a nameless "a separate model" does not establish. It is scoped
    deliberately — the answering models stay redacted under ``SECRET_ENV_KEYS``, and neither the
    evaluator's API key nor its endpoint is ever exposed.
    """

    status: EvaluationStatus
    tool_call_made: bool = Field(
        ..., description="Whether the turn invoked any tool at all — the 'was it grounded' pivot."
    )
    reason: str = Field(
        ..., description="Why this verdict. On UNAVAILABLE, the exception type only — never a "
                         "provider error body, which can echo request headers."
    )
    checks: list[EvaluationCheck] = Field(default_factory=list)
    clarification_suggested: Optional[str] = Field(
        None,
        description="A follow-up question the user could be asked. Advisory: shown in the audit "
                    "popup, never appended to the grounded answer.",
    )
    model: Optional[str] = Field(
        None, description="The independent model that produced this verdict (P59). User-visible."
    )
