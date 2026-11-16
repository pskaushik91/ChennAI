"""A specialist switched off in the saved agent configuration is never run (P83, plan T4.2).

Routing is fixed and the specialists are doubles, so each test names exactly which agents a turn
reached and reads back what the user would be told. No stack, no live model.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from chennai_platform.contracts import AgentOverride, AgentResult, AgentStatus, Claim, DataQuality

from agents import roster
from agents._runtime.context import TurnRequest
from agents.orchestrator import fanout, routing
from agents.orchestrator.orchestrator import run_orchestrator
from tests._helpers import make_ctx

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _TextLLM:
    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs: Any) -> SimpleNamespace:
        msg = SimpleNamespace(content="Combined narrative.", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _claim(agent: str) -> Claim:
    return Claim(text=f"{agent} figure 42", source_system="lms", tool="limits.get_breaches",
                 as_of_date="2026-03-31", data_quality=DataQuality.COMPLETE, value=42.0)


def _wire(monkeypatch, routed: tuple[str, ...]) -> list[str]:
    """Route every turn to ``routed``; each specialist double records that it was awaited."""
    awaited: list[str] = []

    async def route(request, ctx, model):
        return routing.Data(agents=routed)

    def module(name: str):
        async def answer(request, ctx, guard=None) -> AgentResult:
            awaited.append(name)
            return AgentResult(agent=name, status=AgentStatus.OK, claims=[_claim(name)],
                               correlation_id=ctx.correlation_id, narrative=f"{name} says 42.")
        return SimpleNamespace(answer=answer)

    monkeypatch.setattr(routing, "decide_route", route)
    monkeypatch.setattr(fanout, "load_agent_module", module)
    return awaited


def _off(*names: str) -> TurnRequest:
    return TurnRequest.build("Show limits and tickets",
                             overrides={n: AgentOverride(enabled=False) for n in names})


def _limitation(name: str) -> str:
    return (f"The {roster.label_of(name)} specialist is switched off in the agent configuration, "
            "so its part of this answer is missing.")


async def test_one_of_two_switched_off_is_partial_with_the_others_claims(monkeypatch) -> None:
    awaited = _wire(monkeypatch, ("limmon", "jira"))
    stages: list[tuple] = []
    result = await run_orchestrator(_off("jira"), make_ctx(llm=_TextLLM(), model="m", gateway=object()),
                                    progress=lambda *e: stages.append(e))
    assert awaited == ["limmon"]
    assert result.status == AgentStatus.PARTIAL
    assert [c.text for c in result.claims] == ["limmon figure 42"]
    assert _limitation("jira") in result.limitations
    assert not any(tc.agent == "jira" for tc in result.tool_calls)
    assert {a.agent: a.status for a in result.agents_consulted}["jira"] == AgentStatus.FAILED
    flat = [tuple(str(x) for x in e) for e in stages]
    assert any("agent_started" in e[0] and "jira" in e for e in flat)
    assert any("agent_finished" in e[0] and "jira" in e for e in flat)


async def test_the_only_routed_specialist_switched_off_is_an_honest_limitation(monkeypatch) -> None:
    """Review focus 6: no claims, no figure, no crash."""
    from api_app.response import result_to_chat

    awaited = _wire(monkeypatch, ("limmon",))
    result = await run_orchestrator(_off("limmon"), make_ctx(llm=_TextLLM(), model="m", gateway=object()))
    assert awaited == [] and result.claims == [] and result.status == AgentStatus.FAILED
    chat = result_to_chat(result)
    assert chat.error_state is not None and _limitation("limmon") in chat.error_state.message
    assert "42" not in chat.message_markdown


async def test_every_routed_specialist_switched_off_runs_none(monkeypatch) -> None:
    awaited = _wire(monkeypatch, ("limmon", "jira"))
    result = await run_orchestrator(_off("limmon", "jira"),
                                    make_ctx(llm=_TextLLM(), model="m", gateway=object()))
    assert awaited == [] and result.claims == [] and result.status == AgentStatus.FAILED
    assert set(result.limitations) == {_limitation("limmon"), _limitation("jira")}
    assert "42" not in (result.narrative or "")


async def test_switched_on_explicitly_runs_as_normal(monkeypatch) -> None:
    awaited = _wire(monkeypatch, ("limmon",))
    request = TurnRequest.build("q", overrides={"limmon": AgentOverride(enabled=True)})
    result = await run_orchestrator(request, make_ctx(llm=_TextLLM(), model="m", gateway=object()))
    assert awaited == ["limmon"] and result.status == AgentStatus.OK
