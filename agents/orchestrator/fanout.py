"""Run the routed specialists in parallel, each isolated from the others (P45; refactor plan T5.5).

Each specialist spends nearly all its time awaiting the model and the gateway, so a cross-domain
turn costs roughly the slowest one instead of the sum. Invariants:

- the semaphore is created **per call** — a module-level one would latch onto whichever event loop
  touched it first;
- ``agent_started`` fires **inside** the semaphore, so it reports running, not queued;
- ``gather`` keeps **input order**, which ``sectioned_narrative``'s zip, ``merge``'s flatten and the
  API's ``claims[0].as_of_date`` rely on;
- a timeout or exception becomes a FAILED placeholder with **zero claims** (no fabricated
  provenance), while ``CancelledError`` is re-raised — a Stop is never a fake limitation;
- a specialist switched off in the saved agent configuration (P83) is never run: it becomes the
  same kind of placeholder, with its own limitation, and still reports started/finished.

Limits come from ``ctx.settings`` (``config/services.toml``, P66).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from typing import Any

from chennai_platform.contracts import AgentResult, AgentStatus
from chennai_platform.observability import get_logger

from agents import roster
from agents._runtime.context import RunContext, TurnRequest
from agents.load import load_agent_module
from agents.orchestrator.progress import ProgressEmitter, Stage

logger = get_logger("orchestrator")

# guard_factory(agent_name) -> ToolFirstGuard. Evaluation-only seam (P52): supplying a factory lets
# the eval suite own each specialist's guard and read back exactly which tools grounded which agent.
# None is the default — ``run_agent`` constructs its own.
GuardFactory = Callable[[str], Any]


def failed_specialist(name: str, exc: BaseException, ctx: RunContext) -> AgentResult:
    """Placeholder for a specialist that timed out or raised. Only the exception TYPE is shown."""
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        msg = (f"The {name} specialist did not respond within "
               f"{int(ctx.settings.timeouts.specialist)}s, so its part of this answer is missing.")
    else:
        msg = (f"The {name} specialist failed ({type(exc).__name__}), so its part of this "
               "answer is missing.")
    return AgentResult(agent=name, status=AgentStatus.FAILED, claims=[], warnings=[],
                       limitations=[msg], correlation_id=ctx.correlation_id, narrative=None)


def disabled_specialist(name: str, ctx: RunContext) -> AgentResult:
    """Placeholder for a routed specialist that is switched off (P83): no call, no claims."""
    msg = (f"The {roster.label_of(name)} specialist is switched off in the agent configuration, "
           "so its part of this answer is missing.")
    return AgentResult(agent=name, status=AgentStatus.FAILED, claims=[], warnings=[],
                       limitations=[msg], correlation_id=ctx.correlation_id, narrative=None)


def _switched_off(name: str, request: TurnRequest) -> bool:
    override = request.override_for(name)
    return override is not None and override.enabled is False


async def run_specialists(names: Sequence[str], request: TurnRequest, ctx: RunContext,
                          emit: ProgressEmitter, guard_factory: GuardFactory | None) -> list[AgentResult]:
    """One result per name, in ``names`` order; failures isolated into FAILED placeholders."""
    sem = asyncio.Semaphore(ctx.settings.max_concurrent_specialists)

    async def _run_one(name: str) -> AgentResult:
        async with sem:
            emit(Stage.AGENT_STARTED, name)
            if _switched_off(name, request):
                emit(Stage.AGENT_FINISHED, name, AgentStatus.FAILED.value)
                return disabled_specialist(name, ctx)
            result = await asyncio.wait_for(
                load_agent_module(name).answer(
                    request, ctx, guard=guard_factory(name) if guard_factory is not None else None),
                timeout=ctx.settings.timeouts.specialist,
            )
            emit(Stage.AGENT_FINISHED, name, result.status.value)
            return result

    raw = await asyncio.gather(*(_run_one(n) for n in names), return_exceptions=True)
    results: list[AgentResult] = []
    for name, outcome in zip(names, raw, strict=True):
        if isinstance(outcome, asyncio.CancelledError):
            # gather(return_exceptions=True) captures a child's CancelledError; re-raise it, or a
            # cancelled turn would masquerade as every specialist "failing".
            raise outcome
        if isinstance(outcome, BaseException):
            logger.info("specialist failed name=%s err=%s", name, type(outcome).__name__,
                        extra={"correlation_id": ctx.correlation_id})
            emit(Stage.AGENT_FINISHED, name, AgentStatus.FAILED.value)
            results.append(failed_specialist(name, outcome, ctx))
        else:
            results.append(outcome)
    return results
