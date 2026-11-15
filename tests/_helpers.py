"""Shared builders for test doubles (refactor plan T2.2).

``retrieval_models`` builds the typed Atlatica retrieval responses that ``RetrievalClient`` now
returns, so a fake retrieval client hands its callers exactly what the real one would — not a dict.
Only the fields a test cares about need passing; the envelope and provenance are filled in.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from chennai_platform.contracts import (
    ConceptDetailResponse,
    ConceptSearchResponse,
    EntityResolveResponse,
    LineageTraversalResponse,
    VarianceResponse,
)

_AS_OF = "2026-07-01"


def _envelope(as_of_date: str) -> dict[str, Any]:
    return {"source_system": "atlatica", "as_of_date": as_of_date, "data_quality": "COMPLETE",
            "correlation_id": "test",
            "provenance": {"graph_node_ids": [], "source_records": [], "ingested_at": as_of_date}}


def _search(items: list[dict], status: str = "OK", query: str = "q",
            as_of_date: str = _AS_OF) -> ConceptSearchResponse:
    return ConceptSearchResponse.model_validate({
        "query": query, "status": status,
        "items": [{"matched_on": [], "score": 1.0, **i} for i in items], **_envelope(as_of_date)})


def _concept(as_of_date: str = _AS_OF, **fields: Any) -> ConceptDetailResponse:
    return ConceptDetailResponse.model_validate({**fields, **_envelope(as_of_date)})


def _lineage(concept_id: str, edges: list[dict], direction: str = "upstream",
             as_of_date: str = _AS_OF) -> LineageTraversalResponse:
    return LineageTraversalResponse.model_validate({
        "concept_id": concept_id, "direction": direction,
        "edges": [{"depth": n, **e} for n, e in enumerate(edges, start=1)], **_envelope(as_of_date)})


def _variance(items: list[dict], as_of_date: str = _AS_OF) -> VarianceResponse:
    return VarianceResponse.model_validate({"items": items, "total": len(items), **_envelope(as_of_date)})


def _resolve(name: str, status: str, entity: dict | None = None, candidates: list[dict] | None = None,
             as_of_date: str = _AS_OF) -> EntityResolveResponse:
    return EntityResolveResponse.model_validate({
        "name": name, "status": status, "entity": entity, "candidates": candidates or [],
        **_envelope(as_of_date)})


retrieval_models = SimpleNamespace(search=_search, concept=_concept, lineage=_lineage,
                                   variance=_variance, resolve=_resolve, envelope=_envelope)


async def answer_via(module: Any, *, question: str, llm: Any, model: str, correlation_id: str,
                     history: list[dict] | None = None, gateway: Any = None, resolver: Any = None,
                     guard: Any = None, memory_context: str | None = None) -> Any:
    """Call a specialist's ``answer(request, ctx, guard)`` (T4.6) from the keyword set tests use.

    ``gateway`` and ``resolver`` default as the pre-T4.6 ``answer()`` did: a transport-selected
    gateway client (the running stack) and a fresh registry resolver.
    """
    from agents._runtime import RegistryResolver, RunContext, TurnRequest, make_gateway_client

    ctx = RunContext(correlation_id=correlation_id, llm=llm, default_model=model,
                     gateway=gateway or make_gateway_client(), resolver=resolver or RegistryResolver())
    return await module.answer(TurnRequest.build(question, history, memory_context), ctx, guard)


async def evaluate(*, question: str, result: Any, llm: Any, model: str, roster: Any = None,
                   history: list[dict] | None = None, memory_context: str | None = None,
                   reasoning_effort: str | None = None, timeout: float | None = None) -> Any:  # noqa: ASYNC109
    """``evaluate_grounding(request, result, deps)`` (T4.7) from the keyword set the tests use."""
    from chennai_platform.shared.settings import load_settings

    from agents._runtime import TurnRequest
    from agents.evaluator import EvaluatorDeps, evaluate_grounding

    deps = EvaluatorDeps(llm=llm, model=model, roster=roster, reasoning_effort=reasoning_effort,
                         timeout=timeout if timeout is not None else load_settings().timeouts.evaluator)
    return await evaluate_grounding(TurnRequest.build(question, history, memory_context), result, deps)


def make_ctx(*, llm: Any, model: str, correlation_id: str = "test", gateway: Any = None,
             resolver: Any = None, retrieval: Any = None, settings: Any = None) -> Any:
    """A ``RunContext`` with the defaults tests relied on before T5.5: a transport-selected gateway
    client and a fresh registry resolver. ``settings`` overrides the loaded settings."""
    from chennai_platform.shared.settings import load_settings

    from agents._runtime import RegistryResolver, RunContext, make_gateway_client

    return RunContext(correlation_id=correlation_id, llm=llm, default_model=model,
                      gateway=gateway if gateway is not None else make_gateway_client(),
                      resolver=resolver or RegistryResolver(), retrieval=retrieval,
                      settings=settings or load_settings())


def make_request(question: str, history: list[dict] | None = None,
                 memory_context: str | None = None,
                 agent_models: dict[str, str] | None = None) -> Any:
    from agents._runtime import TurnRequest

    return TurnRequest.build(question, history, memory_context, agent_models)


async def orchestrate_via(*, question: str, llm: Any, model: str, correlation_id: str,  # noqa: PLR0913
                          history: list[dict] | None = None, gateway: Any = None,
                          resolver: Any = None, retrieval: Any = None,
                          memory_context: str | None = None,
                          agent_models: dict[str, str] | None = None, progress: Any = None,
                          guard_factory: Any = None, evaluator_llm: Any = None,
                          evaluator_model: str | None = None, evaluator_roster: Any = None,
                          settings: Any = None) -> Any:
    """``run_orchestrator(request, ctx, ...)`` (T5.5) from the keyword set tests use."""
    from chennai_platform.shared.settings import load_settings

    from agents.evaluator import EvaluatorDeps
    from agents.orchestrator.orchestrator import run_orchestrator

    ctx = make_ctx(llm=llm, model=model, correlation_id=correlation_id, gateway=gateway,
                   resolver=resolver, retrieval=retrieval, settings=settings)
    evaluator = None
    if evaluator_llm is not None and evaluator_model:
        evaluator = EvaluatorDeps(llm=evaluator_llm, model=evaluator_model, roster=evaluator_roster,
                                  reasoning_effort=None, timeout=load_settings().timeouts.evaluator)
    return await run_orchestrator(make_request(question, history, memory_context, agent_models),
                                  ctx, progress=progress, guard_factory=guard_factory,
                                  evaluator=evaluator)


def make_runtime(*, llm: Any, model: str, gateway: Any = None, resolver: Any = None,
                 retrieval: Any = None, evaluator: Any = None) -> Any:
    """An ``agents.public.AgentRuntime`` over test doubles, for seeding the API's state (T5.6)."""
    from agents.public import AgentRuntime

    return AgentRuntime(ctx_base=make_ctx(llm=llm, model=model, correlation_id="", gateway=gateway,
                                          resolver=resolver, retrieval=retrieval),
                        evaluator=evaluator)


def api_client(*, runtime: Any, memory: Any = None, config: Any = None,
               agent_config: Any = None) -> Any:
    """A ``TestClient`` over a FRESH API app whose ``app.state`` is pre-seeded (T6.1).

    A fresh app per call, so no seeded state leaks between tests through the module-level ``app``.
    ``TestClient`` is not entered, so the lifespan never runs and nothing real is built.
    """
    from api_app.deps import AppState
    from api_app.main import create_app
    from chennai_platform.shared.settings import load_settings
    from fastapi.testclient import TestClient

    app = create_app()
    app.state.chennai = AppState(
        runtime=runtime, memory=memory, settings=load_settings(), agent_config=agent_config,
        config=config or SimpleNamespace(openai_model="scripted", evaluator_enabled=False,
                                         evaluator_model=None))
    return TestClient(app)
