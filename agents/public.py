"""The one surface ``interfaces/api`` imports from the agent layer (refactor plan T5.6, R-24).

Everything the API needs to answer a turn is here: ``build_runtime`` wires the per-process
clients once — the LLM client, ONE gateway client (the only ``make_gateway_client()`` call outside
tests), the resolver, the retrieval client, the evaluator and the capability-manifest cache — and
``AgentRuntime.run_turn`` stamps the turn's correlation ID onto that context and runs the
orchestrator. ``ready()`` probes THIS runtime's gateway client instead of spawning a new one per
``/ready`` call (BUG-2). Nothing outside ``agents/`` may import ``agents._runtime``
(``tests/structure/test_layering.py``).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import TypedDict

from chennai_platform.contracts import AgentResult
from chennai_platform.observability import get_logger
from chennai_platform.shared.config import Config
from chennai_platform.shared.llm import get_async_llm_client, get_evaluator_client
from chennai_platform.shared.settings import Settings

from agents._runtime import RegistryResolver, RunContext, TurnRequest, make_gateway_client
from agents._runtime.context import ChatLLM
from agents._runtime.retrieval_client import RetrievalClient
from agents.canvas import describe_agents
from agents.evaluator import EvaluatorDeps, build_roster
from agents.load import load_agent_module, preload_all
from agents.orchestrator.orchestrator import ManifestCache, ProgressCallback, run_orchestrator
from agents.roster import EVALUATOR, ORCHESTRATOR, model_selectable_agents

__all__ = [
    "EVALUATOR",
    "MODEL_SELECTABLE_AGENTS",
    "ORCHESTRATOR",
    "AgentRuntime",
    "ChatLLM",
    "LinkedEntity",
    "ProgressCallback",
    "TurnRequest",
    "agent_loaded",
    "build_runtime",
    "describe_agents",
    "link_entities",
    "preload_all",
]

# Agents whose model may be chosen (orchestrator + the six specialists): per request (P29) or saved (P81).
MODEL_SELECTABLE_AGENTS: frozenset[str] = model_selectable_agents()

_PROBE_AGENT = "nse-stress"

logger = get_logger("agents")


class LinkedEntity(TypedDict):
    counterparty_id: str
    display_name: str


def agent_loaded() -> bool:
    """Readiness: a specialist module imports. Needs no runtime, so it works unconfigured."""
    return bool(load_agent_module(_PROBE_AGENT))


@dataclass
class AgentRuntime:
    """One per process. ``ctx_base.correlation_id`` is replaced on every turn."""

    ctx_base: RunContext
    evaluator: EvaluatorDeps | None
    manifest: ManifestCache = field(default_factory=ManifestCache)

    @property
    def llm(self):  # noqa: ANN201 — the provider client; typed as ChatLLM on RunContext
        return self.ctx_base.llm

    @property
    def model(self) -> str:
        return self.ctx_base.default_model

    async def run_turn(self, request: TurnRequest, correlation_id: str,
                       progress: ProgressCallback | None = None, *,
                       evaluate: bool = True) -> AgentResult:
        """``evaluate=False`` skips the grounding audit for this turn: the saved agent
        configuration switched the evaluator off (P83)."""
        ctx = dataclasses.replace(self.ctx_base, correlation_id=correlation_id)
        return await run_orchestrator(request, ctx, progress=progress,
                                      evaluator=self.evaluator if evaluate else None,
                                      manifest=self.manifest)

    async def ready(self) -> dict[str, bool]:
        """Readiness over this runtime's own clients; a probe that raises reports False."""
        try:
            await self.ctx_base.gateway.list_tools(_PROBE_AGENT)
            gateway = True
        except Exception as e:  # noqa: BLE001 — readiness reports, never raises
            logger.info("gateway probe failed: %s", type(e).__name__)  # BUG-12: type only
            gateway = False
        try:
            loaded = agent_loaded()
        except Exception as e:  # noqa: BLE001
            logger.info("agent load probe failed: %s", type(e).__name__)
            loaded = False
        return {"agent_loaded": loaded, "gateway": gateway}

    async def aclose(self) -> None:
        """Shut down the gateway client (the stdio transport holds server subprocesses, P47)."""
        aclose = getattr(self.ctx_base.gateway, "aclose", None)
        if aclose is not None:
            await aclose()


def _evaluator(config: Config, settings: Settings) -> EvaluatorDeps | None:
    """P58: the independent grounding evaluator on its own provider; None when unconfigured."""
    llm = get_evaluator_client(config)
    if llm is None or not config.evaluator_model:
        return None
    return EvaluatorDeps(llm=llm, model=config.evaluator_model, roster=build_roster(),
                         reasoning_effort=config.evaluator_reasoning_effort,
                         timeout=settings.timeouts.evaluator)


def build_runtime(config: Config, settings: Settings) -> AgentRuntime:
    ctx = RunContext(correlation_id="", llm=get_async_llm_client(config),
                     default_model=config.openai_model, gateway=make_gateway_client(settings),
                     resolver=RegistryResolver(), retrieval=RetrievalClient(), settings=settings)
    return AgentRuntime(ctx_base=ctx, evaluator=_evaluator(config, settings))


def link_entities(runtime: AgentRuntime, message: str) -> list[LinkedEntity]:
    """Deterministic entity-linking against the canonical registry (grounded, no LLM)."""
    resolver = runtime.ctx_base.resolver
    return [LinkedEntity(counterparty_id=res.counterparty_id,
                         display_name=resolver.display_name(res.counterparty_id))
            for res in resolver.scan_message(message)
            if res.status == "resolved" and res.counterparty_id]
