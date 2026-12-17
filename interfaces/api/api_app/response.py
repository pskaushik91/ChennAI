"""``AgentResult`` → ``ChatResponse``: the pure mapping onto the chat contract (T6.1, T6.2).

Everything here is derived from the result in code, never from prose. ``tools_used`` stays
claim-derived ("tools that grounded a claim"); the complete ledger travels separately as
``tool_calls`` (P58), so neither field has to lie to serve the other.
"""

from __future__ import annotations

from collections.abc import Mapping

from chennai_platform.contracts import (
    AgentConfigStamp,
    ChatResponse,
    ConversationCost,
    DataQuality,
    ErrorState,
    ModelCost,
    ProvenanceItem,
)
from chennai_platform.contracts.agent_result import AgentResult, AgentStatus
from chennai_platform.shared.usage import ModelTally

_CONTEXT_SOURCE = "atlatica"  # the knowledge layer's source_system on context claims
_QUALITY_ORDER = {DataQuality.STALE: 0, DataQuality.PARTIAL: 1, DataQuality.COMPLETE: 2}

_NO_GROUNDED_DATA = (
    "I couldn't ground that with live data just now. I can help with NSE utilization vs. "
    "limits for a counterparty, product-level exposure, or the list of counterparties I "
    "have data on."
)


def _as_of(result: AgentResult) -> str | None:
    """The latest reporting date among the data claims (BUG-7) — the date ``severity`` describes.

    Atlatica context claims date the answer only when there is nothing else: they are meaning and
    lineage, never data (root rule 5), and synthesis appends them after the data claims.
    """
    data = [c for c in result.claims if c.source_system != _CONTEXT_SOURCE] or result.claims
    return max((c.as_of_date for c in data), default=None)


def _data_quality(result: AgentResult) -> DataQuality | None:
    qualities = [c.data_quality for c in result.claims]
    if result.status == AgentStatus.PARTIAL:
        # A specialist timed out or failed (P45): some domains are genuinely missing, so the
        # response's data quality must say PARTIAL even though every claim we DID get is complete.
        # The order below keeps STALE winning over PARTIAL.
        qualities.append(DataQuality.PARTIAL)
    return min(qualities, key=_QUALITY_ORDER.__getitem__) if qualities else None


def _message(result: AgentResult) -> tuple[str, ErrorState | None]:
    """PARTIAL keeps the grounded narrative — the missing domains are carried by ``limitations``,
    which the UI renders with a LIMITED badge. Only a turn with nothing grounded gets an
    ``error_state``: an honest but friendly limitation, never a fake answer or a blunt "no"."""
    if result.status in (AgentStatus.OK, AgentStatus.PARTIAL):
        return result.narrative or "\n".join(f"- {c.text}" for c in result.claims), None
    lim = " ".join(result.limitations) or _NO_GROUNDED_DATA
    code = "NO_GROUNDED_DATA" if result.status != AgentStatus.REFUSED else "OUT_OF_SCOPE"
    return lim, ErrorState(code=code, message=lim)


def result_to_chat(result: AgentResult, agent_config: AgentConfigStamp | None = None) -> ChatResponse:
    message, error_state = _message(result)
    return ChatResponse(
        message_markdown=message,
        provenance=[ProvenanceItem(text=c.text, source_system=c.source_system, tool=c.tool,
                                   as_of_date=c.as_of_date, data_quality=c.data_quality)
                    for c in result.claims],
        source_systems=sorted({c.source_system for c in result.claims}),
        tools_used=sorted({c.tool for c in result.claims}),
        as_of_date=_as_of(result),
        data_quality=_data_quality(result),
        correlation_id=result.correlation_id,
        severity=result.severity,  # computed by the agent layer, beside the thresholds (P73)
        warnings=result.warnings,
        limitations=result.limitations,
        error_state=error_state,
        # P58 — the grounding audit, passed through faithfully. This layer never synthesizes a
        # ledger entry or a verdict; it only transports what the runtime recorded.
        tool_calls=result.tool_calls,
        agents_consulted=result.agents_consulted,
        evaluation=result.evaluation,
        agent_config=agent_config,
    )


def internal_error(correlation_id: str) -> ChatResponse:
    """The sanitized failure answer — never a stack trace, raw payload or secret."""
    return ChatResponse(
        message_markdown=("⚠️ The service hit an internal error handling this request. "
                          "No grounded answer was produced."),
        correlation_id=correlation_id,
        error_state=ErrorState(code="INTERNAL_ERROR", message="Internal error; see server logs."),
    )


def conversation_cost(tallies: Mapping[str, ModelTally]) -> ConversationCost | None:
    """Per-model tallies as the chat contract's cost: the total, whether every call was priced,
    and the models by cost, highest first (P86). None when nothing was ever called."""
    if not tallies:
        return None
    by_model = sorted((ModelCost(model=m, usd=t.usd, calls=t.calls) for m, t in tallies.items()),
                      key=lambda c: (-c.usd, c.model))
    return ConversationCost(total_usd=sum(t.usd for t in tallies.values()),
                            complete=all(t.unreported == 0 for t in tallies.values()),
                            by_model=by_model)
