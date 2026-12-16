"""Orchestrator: the turn pipeline (refactor plan T5.5; decisions P14–P16, P28, P29, P45, P58).

The orchestrator is the **face of ChennAI**: it answers conversational turns itself and reaches into
specialists only when a turn needs domain data, then owns the single user-facing answer. One turn
is a pipeline of named steps, each returning an answer ("handled") or None ("continue"):

    _route → _try_lineage → _try_clarify → _resolve_entities → _run_and_combine

- ``_route`` — keyword routing first, the LLM router when that is empty or multi-domain
  (``routing.py``); a conversational turn is answered from the live tool manifest
  (``conversation.py``).
- ``_try_lineage`` — a provenance question is answered from Atlatica's graph (``lineage.py``).
- ``_try_clarify`` — an ambiguous alias gets the candidates, never an auto-pick (``entities.py``, F2).
- ``_resolve_entities`` — every unambiguous entity in the question is resolved in code and handed
  to the specialists on ``TurnRequest.resolved_entities`` (T7.3).
- ``_run_and_combine`` — parallel, isolated specialists (``fanout.py``), then the specialist's own
  narrative enriched with Atlatica context (one domain) or ONE synthesized, code-merged answer with
  F5 conflicts flagged (``synthesis.py``).

Progress fires ``classifying → resolving_entities → agent_started/agent_finished (one pair per
specialist, interleaved) → synthesizing → evaluating``; the API adds ``final``. Per-agent models
(P29) come from ``ctx.model_for(name, request)``. ``run_orchestrator`` attaches the independent
grounding verdict once, after whichever step answered (P58).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from chennai_platform.contracts import AgentConsulted, AgentResult, ToolCallRecord
from chennai_platform.observability import get_logger

from agents._runtime.context import RunContext, TurnRequest
from agents.evaluator import EvaluatorDeps, evaluate_grounding, not_applicable_verdict
from agents.orchestrator import entities, fanout, lineage, routing, synthesis
from agents.orchestrator.conversation import (
    ManifestCache,
    capability_manifest,
    conversational_reply,
)
from agents.orchestrator.fanout import GuardFactory
from agents.orchestrator.progress import ProgressCallback, ProgressEmitter, Stage
from agents.orchestrator.prompts import enrich_system

__all__ = ["GuardFactory", "ManifestCache", "ProgressCallback", "Stage", "run_orchestrator"]

logger = get_logger("orchestrator")


@dataclass
class _Turn:
    """What the pipeline steps share for one turn. ``agents`` is filled by ``_route``."""

    request: TurnRequest
    ctx: RunContext
    emit: ProgressEmitter
    guard_factory: GuardFactory | None
    manifest: ManifestCache | None
    agents: tuple[str, ...] = ()
    prelude_ledger: list[ToolCallRecord] = field(default_factory=list)

    @property
    def model(self) -> str:
        """The orchestrator's own model for routing, conversation and synthesis (P29)."""
        return self.ctx.model_for("orchestrator", self.request)

    def log(self, msg: str, *args: object) -> None:
        logger.info(msg, *args, extra={"correlation_id": self.ctx.correlation_id})


async def _route(t: _Turn) -> AgentResult | None:
    """A greeting NEVER fans out to specialists (P28): the orchestrator answers it itself."""
    t.emit(Stage.CLASSIFYING)
    decision = await routing.decide_route(t.request, t.ctx, t.model)
    if isinstance(decision, routing.Data):
        t.agents = decision.agents
        return None
    manifest = (await t.manifest.get(t.ctx.gateway) if t.manifest is not None
                else await capability_manifest(t.ctx.gateway))
    return await conversational_reply(t.request, t.ctx, t.model, manifest)


async def _try_lineage(t: _Turn) -> AgentResult | None:
    """S17: a lineage question is answered from Atlatica, never live figures; else fall through."""
    if not lineage.is_lineage_context(t.request.question):
        return None
    result = await lineage.lineage_context_reply(t.request.question, t.ctx.retrieval,
                                                 t.ctx.correlation_id, t.prelude_ledger)
    if result is not None:
        t.log("route=lineage-context")
    return result


async def _try_clarify(t: _Turn) -> AgentResult | None:
    """F2 — an ambiguous entity gets a clarification, never an auto-pick."""
    t.emit(Stage.RESOLVING_ENTITIES)
    amb = await entities.detect_ambiguous(t.request.question, t.ctx.resolver, t.ctx.retrieval,
                                          t.prelude_ledger)
    if amb is None:
        return None
    t.log("route=clarify ambiguous=%s", amb[0])
    return entities.clarification(amb[0], amb[1], t.ctx.correlation_id, t.prelude_ledger)


async def _resolve_entities(t: _Turn) -> None:
    """Every unambiguous entity is resolved here, so specialists receive canonical IDs (T7.3)."""
    resolved = entities.resolve_mentions(t.request.question, t.ctx.resolver, t.prelude_ledger)
    if resolved:
        t.request = t.request.with_resolved(resolved)
    return None


async def _single_domain(t: _Turn, r: AgentResult) -> AgentResult:
    """Keep the specialist's (richer) narrative; with Atlatica reachable and grounded claims, weave
    in knowledge context and credit it. Otherwise a pure pass-through."""
    # Recorded before the relabel below erases which specialist actually ran (P58).
    r.agents_consulted = [AgentConsulted(agent=t.agents[0], status=r.status)]
    r.agent = "orchestrator"
    if r.claims and t.ctx.retrieval is not None:
        t.emit(Stage.SYNTHESIZING)
        ledger = list(r.tool_calls)
        writer = synthesis.Writer(t.ctx.llm, t.model,
                                  enrich_system(t.request.override_for("orchestrator")))
        narrative, atlatica_claims = await synthesis.enrich_single(
            writer, t.request.question, r, t.ctx.retrieval, ledger)
        r.tool_calls = ledger
        if narrative:
            r.narrative = narrative
        if atlatica_claims:
            r.claims = list(r.claims) + atlatica_claims
    return r


async def _run_and_combine(t: _Turn) -> AgentResult:
    t.log("route agents=%s", ",".join(t.agents))
    results = await fanout.run_specialists(t.agents, t.request, t.ctx, t.emit, t.guard_factory)
    if len(results) == 1:
        result = await _single_domain(t, results[0])
    else:
        t.emit(Stage.SYNTHESIZING)
        result = await synthesis.merge(results, list(t.agents), t.request, t.ctx, t.model)
    # P58: the lineage and entity lookups that ran before fan-out really executed, so they lead
    # the ledger — a fall-through must not erase them (they came first, so order is kept).
    result.tool_calls = t.prelude_ledger + list(result.tool_calls)
    return result


async def _orchestrate(t: _Turn) -> AgentResult:
    for step in (_route, _try_lineage, _try_clarify, _resolve_entities):
        result = await step(t)
        if result is not None:
            return result
    return await _run_and_combine(t)


async def run_orchestrator(request: TurnRequest, ctx: RunContext, *,
                           progress: ProgressCallback | None = None,
                           guard_factory: GuardFactory | None = None,
                           evaluator: EvaluatorDeps | None = None,
                           manifest: ManifestCache | None = None) -> AgentResult:
    """Run one turn, then attach the independent grounding verdict (P58).

    ``evaluator=None`` leaves ``evaluation`` null on EVERY turn, so switching the feature off is
    uniform. ``manifest`` is the per-process capability-manifest cache (``AgentRuntime``).
    """
    emit = ProgressEmitter(progress)
    result = await _orchestrate(_Turn(request, ctx, emit, guard_factory, manifest))
    if evaluator is None:
        return result
    # Nothing to ground -> nothing to evaluate. This is `not claims and not tool_calls`, NOT "the
    # route was conversational": a FAILED data turn has no claims but DOES have tool calls, and
    # that is precisely the turn worth evaluating.
    if not result.claims and not result.tool_calls:
        result.evaluation = not_applicable_verdict(result)
        return result
    emit(Stage.EVALUATING)
    result.evaluation = await evaluate_grounding(request, result, evaluator, ctx.correlation_id)
    return result
