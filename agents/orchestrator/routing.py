"""Which specialists a turn needs, if any (refactor plan T5.1, R-25; decisions P15, P28).

- **Deterministic first (P15):** ``classify`` matches each roster agent's keywords in
  ``ROUTE_ORDER`` precedence, so a clearly single-domain turn routes without a model.
- **LLM router (P28):** ``llm_route`` decides conversational-vs-data when the keyword route is
  empty, and refines a multi-domain keyword hit. Any model or parse failure returns None.
- ``decide_route`` holds the rule that joins them: empty → ask the model (no answer, or a
  conversational one, means conversational); several → let the model narrow it, else keep them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from chennai_platform.observability import get_logger
from chennai_platform.shared.llm import CallOptions, chat_complete, parse_json_reply
from pydantic import BaseModel

from agents import roster
from agents._runtime.context import RunContext, TurnRequest
from agents.orchestrator.prompts import ROUTER_SYSTEM

logger = get_logger("orchestrator")

# How much conversation the router sees (R-10).
_ROUTER_HISTORY_TURNS = 4          # enough to resolve "it" / "that"
_ROUTER_QUESTION_CHARS = 2000      # router input bound; the full question still reaches specialists
_MAX_ROUTED_AGENTS = 3


@dataclass(frozen=True)
class Conversational:
    """The orchestrator answers this turn itself; no specialist runs."""


@dataclass(frozen=True)
class Data:
    """A data turn for these specialists, most relevant first."""

    agents: tuple[str, ...]


RouteDecision = Conversational | Data


class _RouterReply(BaseModel):
    """The router's JSON reply. Permissive on purpose: unknown agents are filtered below, not here."""

    kind: Any = None
    agents: list[Any] = []


def classify(question: str) -> list[str]:
    """Deterministic keyword routing → ordered list of specialist agents (may be empty).

    Precedence is ``roster.ROUTE_ORDER``; keywords are each agent's ``AgentInfo.keywords``.
    """
    q = question.lower()
    matched: list[str] = []
    for agent in roster.in_order(roster.ROUTE_ORDER):
        if any(kw in q for kw in agent.keywords) and agent.name not in matched:
            matched.append(agent.name)
    return matched


def _router_messages(request: TurnRequest) -> list[dict]:
    msgs = [{"role": "system", "content": ROUTER_SYSTEM}]
    for turn in request.history[-_ROUTER_HISTORY_TURNS:]:  # helps "it"/"that" follow-ups
        msgs.append({"role": turn.role, "content": turn.content})
    msgs.append({"role": "user", "content": request.question[:_ROUTER_QUESTION_CHARS]})
    return msgs


def _known_agents(names: list[Any]) -> tuple[str, ...]:
    """The router's agent names that are real specialists, de-duplicated, at most three."""
    out: list[str] = []
    for a in names:
        if a in roster.specialist_names() and a not in out:
            out.append(a)
    return tuple(out[:_MAX_ROUTED_AGENTS])


async def llm_route(request: TurnRequest, ctx: RunContext, model: str) -> RouteDecision | None:
    """LLM triage (P28): conversational vs data (+ which agents); None on any failure."""
    try:
        reply = await chat_complete(ctx.llm, model=model, messages=_router_messages(request),
                                    options=CallOptions(json_mode=True))
        decision = parse_json_reply(reply, _RouterReply)
        if decision is None:
            return None
        if decision.kind == "conversational":
            return Conversational()
        agents = _known_agents(decision.agents)
        return Data(agents) if agents else None
    except Exception as e:  # deterministic routing / safe fallback remains
        # BUG-12: a silently degraded route is invisible without this line. Type only (P45).
        logger.info("llm route failed: %s", type(e).__name__)
        return None


async def decide_route(request: TurnRequest, ctx: RunContext, model: str) -> RouteDecision:
    """Keyword route first; the model only when that is empty or names several agents."""
    cid = {"correlation_id": ctx.correlation_id}
    agents = classify(request.question)
    if not agents:
        route = await llm_route(request, ctx, model)
        if not isinstance(route, Data):
            logger.info("route=conversational", extra=cid)
            return Conversational()
        return route
    if len(agents) > 1:
        refined = await llm_route(request, ctx, model)
        if isinstance(refined, Data):
            logger.info("route llm=%s (deterministic=%s)", ",".join(refined.agents),
                        ",".join(agents), extra=cid)
            return refined
    return Data(tuple(agents))
