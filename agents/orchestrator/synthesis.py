"""Turning specialist results into the one answer the user sees (refactor plan T5.4; P14, P28, P58).

- ``merge`` (cross-domain) flattens the specialists' grounded claims in code, records which agents
  ran and every tool call, flags F5 conflicts, and asks the model for ONE narrative over the claim
  texts — falling back to ``sectioned_narrative`` (no model) on any failure.
- ``enrich_single`` (single-domain) keeps the specialist's narrative and only weaves in Atlatica
  context.
- Both offer the Atlatica knowledge tools through the shared ``run_tool_loop`` (T4.3); each
  knowledge call the model makes is recorded in the ledger and credited by an ``atlatica_claim``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from chennai_platform.contracts import (
    AgentConsulted,
    AgentErrorCode,
    AgentResult,
    AgentStatus,
    Claim,
    DataQuality,
    ToolCallRecord,
)
from chennai_platform.observability import get_logger
from chennai_platform.shared import ANCHOR_AS_OF_DATE

from agents._runtime import material_findings_directive
from agents._runtime.context import ChatLLM, RunContext, TurnRequest
from agents._runtime.retrieval_client import RetrievalClient
from agents._runtime.tool_loop import LoopSpec, ToolCall, run_tool_loop
from agents.domain.labels import source_label
from agents.domain.thresholds import severity_of_claims
from agents.domain.tool_names import KnowledgeTool
from agents.orchestrator import knowledge_tools
from agents.orchestrator.conflicts import detect_conflicts
from agents.orchestrator.prompts import ENRICH_SINGLE_SYSTEM, SYNTHESIS_SYSTEM, synthesis_system

logger = get_logger("orchestrator")

_ENRICH_ITERS = 4


# ---- Atlatica provenance claims ---------------------------------------------------------------

def _search_text(result: dict) -> str | None:
    names = ", ".join(i.get("name", "") for i in result.get("items", []) if i.get("name"))
    return f"Definitions/meaning from Atlatica for: {names}." if names else None


def _concept_text(result: dict) -> str | None:
    name = result.get("name")
    if not name:
        return None
    parts = [f"Concept detail from Atlatica: {name}"]
    if result.get("owner"):
        parts.append(f"owner {result['owner']}")
    if result.get("data_quality"):
        parts.append(f"data-quality {result['data_quality']}")
    return ", ".join(parts) + "."


def _lineage_text(result: dict) -> str | None:
    edges = result.get("edges", [])
    if not edges:
        return None
    return (f"Lineage from Atlatica for {result.get('concept_id', 'the metric')} "
            f"({result.get('direction', 'upstream')}, {len(edges)} hop(s)).")


def _anomalies_text(result: dict) -> str | None:
    flags = result.get("items", [])
    return (f"Data-quality anomaly scan from Atlatica: "
            f"{result.get('total', len(flags))} flag(s)"
            + (": " + ", ".join(f"{f.get('name')} [{f.get('flag')}]" for f in flags) if flags else "")
            + ".")


_CLAIM_TEXT: dict[str, Callable[[dict], str | None]] = {
    "atlatica_search_concepts": _search_text,
    "atlatica_get_concept": _concept_text,
    "atlatica_get_lineage": _lineage_text,
    "atlatica_data_quality_anomalies": _anomalies_text,
}


def atlatica_claim(tool_name: str, result: dict, as_of_fallback: str) -> Claim | None:
    """One compact Atlatica context Claim summarising what a knowledge tool surfaced, so the
    answer's provenance visibly credits the retrieval layer (never a live value — value=None)."""
    builder = _CLAIM_TEXT.get(tool_name)
    text = builder(result) if builder else None
    if text is None:
        return None
    return Claim(text=text, value=None, unit=None, source_system="atlatica",
                 tool=knowledge_tools.PROVENANCE_TOOL.get(tool_name, KnowledgeTool.SEARCH),
                 as_of_date=result.get("as_of_date") or as_of_fallback,
                 data_quality=DataQuality.COMPLETE)


# ---- the enrichment loop ----------------------------------------------------------------------

def _knowledge_record(call: ToolCall, result: dict) -> ToolCallRecord:
    # Atlatica context can end up quoted in the answer, so the call that produced it belongs in
    # the audit even though it never supplies a figure (P58). A name outside KNOWLEDGE_TOOLS is
    # recorded AS ITSELF: defaulting it to "atlatica.search" would name a tool that was never
    # called, which is the one thing the ledger must never do.
    known = call.name in knowledge_tools.PROVENANCE_TOOL
    ok = bool(result.get("available"))
    return ToolCallRecord(
        agent="orchestrator",
        tool=knowledge_tools.PROVENANCE_TOOL[call.name] if known else call.name,
        kind="knowledge", arguments=dict(call.arguments), ok=ok,
        error_code=(None if ok
                    else (AgentErrorCode.RETRIEVAL_NO_RESULT if known else AgentErrorCode.UNKNOWN_TOOL)),
    )


@dataclass(frozen=True)
class Writer:
    """Who writes the answer: the client, the model, and the system prompt — ``None`` means the
    default for that step (the saved orchestrator edit is resolved by the caller, P81)."""

    llm: ChatLLM
    model: str
    system: str | None = None


async def _run_enrichment_loop(
    llm: ChatLLM, model: str, messages: list[dict], retrieval: RetrievalClient | None,
    as_of_fallback: str, ledger: list[ToolCallRecord] | None = None,
) -> tuple[str | None, list[Claim]]:
    """The shared bounded tool loop, offering the knowledge tools only when retrieval is present —
    so with retrieval absent this is exactly one completion. ``(text, provenance_claims)``; text is
    None on any model failure so the caller uses its deterministic fallback."""
    prov: list[Claim] = []

    async def dispatch(call: ToolCall) -> dict:
        result = await knowledge_tools.dispatch(call.name, call.arguments, retrieval)
        if ledger is not None:
            ledger.append(_knowledge_record(call, result))
        if result.get("available"):
            claim = atlatica_claim(call.name, result, as_of_fallback)
            if claim is not None:
                prov.append(claim)
        return result

    tools = knowledge_tools.KNOWLEDGE_TOOLS if retrieval is not None else None
    try:
        outcome = await run_tool_loop(llm, model=model, messages=messages, spec=LoopSpec(
            tools=tools, dispatch=dispatch, max_iters=_ENRICH_ITERS, finalize_on_exhaustion=True))
    except Exception as e:
        # BUG-12: an enrichment failure falls back to the deterministic narrative; say so in logs.
        logger.info("enrichment failed: %s", type(e).__name__)
        return None, prov
    return outcome.text or None, prov


# ---- synthesis --------------------------------------------------------------------------------

def _fact_block(results: list[AgentResult]) -> str | None:
    grouped: dict[str, list[str]] = {}
    for r in results:
        for c in r.claims:
            grouped.setdefault(source_label(c.source_system), []).append(c.text)
    if not grouped:
        return None
    block = "\n\n".join(
        f"From {label}:\n" + "\n".join(f"- {t}" for t in texts) for label, texts in grouped.items()
    )
    # Specialists compute material findings (e.g. a HARD BREACH row) in code. Passing only claim
    # texts dropped them here, so a cross-domain answer could narrate a clean status from one row
    # of a hierarchy while the code-computed severity badge said BREACH.
    return block + material_findings_directive([w for r in results for w in r.warnings])


async def synthesize(
    writer: Writer, question: str, results: list[AgentResult],
    retrieval: RetrievalClient | None = None, ledger: list[ToolCallRecord] | None = None,
) -> tuple[str | None, list[Claim]]:
    """Cross-domain: one flowing narrative restating the specialists' grounded claim texts,
    optionally enriched with Atlatica context. ``(None, [])`` when there is nothing grounded."""
    fact_block = _fact_block(results)
    if fact_block is None:
        return None, []
    as_of_fallback = next((c.as_of_date for r in results for c in r.claims), ANCHOR_AS_OF_DATE)
    messages: list[dict] = [
        {"role": "system", "content": writer.system or SYNTHESIS_SYSTEM},
        {"role": "user", "content": f"User question: {question}\n\nGrounded facts:\n{fact_block}"},
    ]
    return await _run_enrichment_loop(writer.llm, writer.model, messages, retrieval, as_of_fallback,
                                      ledger)


async def enrich_single(
    writer: Writer, question: str, result: AgentResult, retrieval: RetrievalClient,
    ledger: list[ToolCallRecord] | None = None,
) -> tuple[str | None, list[Claim]]:
    """Single-domain: keep the specialist's own (richer) narrative and only weave in Atlatica
    context. A None narrative means keep the specialist's original."""
    as_of_fallback = next((c.as_of_date for c in result.claims), ANCHOR_AS_OF_DATE)
    # The specialist's narrative already states every grounded figure; feed only that as the answer
    # to enrich (no separate fact block — that invited the model to echo scaffolding into the reply).
    messages: list[dict] = [
        {"role": "system", "content": writer.system or ENRICH_SINGLE_SYSTEM},
        {"role": "user", "content": (
            f"User question: {question}\n\nThe answer to return (enrich only; preserve it exactly):\n"
            f"{result.narrative or ''}"
        )},
    ]
    return await _run_enrichment_loop(writer.llm, writer.model, messages, retrieval, as_of_fallback,
                                      ledger)


def sectioned_narrative(results: list[AgentResult], agents: list[str]) -> str | None:
    """Deterministic source-sectioned narrative — the synthesis fallback (no LLM, no re-typing)."""
    sections: list[str] = []
    for agent, r in zip(agents, results, strict=True):
        if r.narrative and r.claims:
            src = sorted({source_label(c.source_system) for c in r.claims})
            header = f"**{' + '.join(src)}**" if src else f"**{agent}**"
            sections.append(f"{header}\n\n{r.narrative.strip()}")
        elif r.narrative:
            sections.append(r.narrative.strip())
    return "\n\n---\n\n".join(sections) if sections else None


def _turn_status(claims: list[Claim], results: list[AgentResult]) -> AgentStatus:
    """P45: a specialist that failed contributes a limitation but no claims, so a turn where some
    domains answered and others did not is honestly PARTIAL."""
    if not claims:
        return (AgentStatus.FAILED if all(r.status == AgentStatus.FAILED for r in results)
                else AgentStatus.OK)
    if any(r.status == AgentStatus.FAILED for r in results):
        return AgentStatus.PARTIAL
    return AgentStatus.OK


async def merge(results: list[AgentResult], agents: list[str], request: TurnRequest,
                ctx: RunContext, model: str) -> AgentResult:
    """Cross-domain: ONE grounded answer from the specialists' claims, in ``results`` order."""
    claims = [c for r in results for c in r.claims]
    warnings = [w for r in results for w in r.warnings]
    # P58. Claims are flattened and the result relabelled "orchestrator", so agent attribution
    # survives only in the ledger (each record carries its specialist; `gather` preserved input
    # order). `agents_consulted` is recorded SEPARATELY because a REFUSED or timed-out specialist
    # makes no tool call and would vanish from a derived list.
    ledger: list[ToolCallRecord] = [tc for r in results for tc in r.tool_calls]
    consulted = [AgentConsulted(agent=n, status=r.status) for n, r in zip(agents, results, strict=True)]
    conflicts = detect_conflicts(results)
    warnings.extend(conflicts)

    narrative: str | None = None
    atlatica_claims: list[Claim] = []
    if claims:
        writer = Writer(ctx.llm, model, synthesis_system(request.override_for("orchestrator")))
        narrative, atlatica_claims = await synthesize(writer, request.question, results,
                                                      ctx.retrieval, ledger)
    if narrative is None:
        narrative = sectioned_narrative(results, agents)
        atlatica_claims = []  # fell back to the deterministic narrative; no enrichment was used
    if conflicts:
        # F5 stays code-enforced: the flagged discrepancy is appended regardless of the prose.
        narrative = (narrative or "") + "\n\n> ⚠️ " + " ".join(conflicts)
    # Atlatica context claims are appended so the answer's provenance visibly credits the knowledge
    # layer (they carry value=None — meaning/structure, never a live figure).
    return AgentResult(agent="orchestrator", status=_turn_status(claims, results),
                       claims=claims + atlatica_claims, warnings=warnings,
                       limitations=[lim for r in results for lim in r.limitations],
                       correlation_id=ctx.correlation_id, narrative=narrative, tool_calls=ledger,
                       agents_consulted=consulted,
                       # Over the MERGED claims' latest date — not the worst per-agent flag, which
                       # differs when the specialists' latest dates differ (P73).
                       severity=severity_of_claims(claims))
