"""Agents honour saved Agent Canvas edits (P81, plan T2.3), with every locked rule intact."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from chennai_platform.contracts import AgentOverride, AgentStatus, PromptOverride

from agents._runtime import run_agent
from agents._runtime.context import RunContext, TurnRequest
from agents.load import load_agent_module
from agents.orchestrator import conversation, prompts, synthesis

pytestmark = pytest.mark.anyio


class _RecordingLLM:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        msg = SimpleNamespace(content="ok", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class _Gateway:
    async def list_tools(self, agent: str | None = None) -> list[dict]:
        return []


def _ctx(llm: _RecordingLLM) -> RunContext:
    return RunContext(correlation_id="o-1", llm=llm, default_model="default-m",
                      gateway=_Gateway(), resolver=None)


def _edit(**prompt: Any) -> dict[str, AgentOverride]:
    return {"limmon": AgentOverride(prompt=PromptOverride(**prompt))}


async def _sent(name: str, request: TurnRequest) -> tuple[str, str]:
    llm = _RecordingLLM()
    await run_agent(load_agent_module(name).build_spec(), request, _ctx(llm))
    return llm.calls[0]["messages"][0]["content"], llm.calls[0]["model"]


async def test_no_override_sends_todays_prompt() -> None:
    spec = load_agent_module("limmon").build_spec()
    sent, model = await _sent("limmon", TurnRequest("hello"))
    assert sent.startswith(spec.system_prompt + "\n\nREPORTING DATES: ")
    assert model == "default-m"


async def test_a_goal_edit_is_sent_and_every_locked_rule_stays() -> None:
    spec = load_agent_module("limmon").build_spec()
    sent, _ = await _sent("limmon", TurnRequest.build("hello", overrides=_edit(sections={"goal": "Edited goal."})))
    assert "GOAL: Edited goal.\n" in sent
    assert spec.prompt_sections["goal"] not in sent
    for rule in spec.locked_rules:
        assert f"- {rule}" in sent


async def test_an_extra_instruction_is_a_constraint_line() -> None:
    sent, _ = await _sent("limmon", TurnRequest.build("hello", overrides=_edit(extra_instructions=["Be brief."])))
    assert "- Be brief." in sent.splitlines()


async def test_a_saved_model_is_used_and_a_request_model_beats_it() -> None:
    saved = {"limmon": AgentOverride(model="saved-m")}
    _, model = await _sent("limmon", TurnRequest.build("hello", overrides=saved))
    assert model == "saved-m"
    _, model = await _sent("limmon", TurnRequest.build("hello", agent_models={"limmon": "req-m"},
                                                        overrides=saved))
    assert model == "req-m"


async def test_a_specialist_edit_does_not_leak_into_another() -> None:
    jira = load_agent_module("jira").build_spec()
    sent, _ = await _sent("jira", TurnRequest.build("hello", overrides=_edit(sections={"goal": "LEAK"})))
    assert "LEAK" not in sent and sent.startswith(jira.system_prompt)


async def test_a_brace_in_the_conversation_persona_neither_raises_nor_breaks_the_manifest() -> None:
    llm = _RecordingLLM()
    edit = {"orchestrator": AgentOverride(prompt=PromptOverride(
        sections={"conversation": "You are ChennAI {not_a_field} {manifest}."}))}
    result = await conversation.conversational_reply(TurnRequest.build("hi", overrides=edit),
                                                     _ctx(llm), "m", "THE-MANIFEST")
    sent = llm.calls[0]["messages"][0]["content"]
    assert result.narrative == "ok"
    assert sent.startswith("You are ChennAI {not_a_field} {manifest}. ")
    assert sent.endswith("THE-MANIFEST") and prompts.CONVERSATION_RULES.split("{")[0] in sent


async def test_a_synthesis_edit_keeps_the_locked_rules() -> None:
    system = prompts.synthesis_system(AgentOverride(prompt=PromptOverride(sections={"synthesis": "  Short.  "})))
    assert system == "Short. " + prompts.SYNTHESIS_RULES
    assert prompts.synthesis_system(None) == prompts.SYNTHESIS_SYSTEM
    assert prompts.enrich_system(None) == prompts.ENRICH_SINGLE_SYSTEM
    llm = _RecordingLLM()
    from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality

    r = AgentResult(agent="limmon", status=AgentStatus.OK, correlation_id="c", claims=[Claim(
        text="x", source_system="lms", tool="limits.get_status", as_of_date="2026-01-01",
        data_quality=DataQuality.COMPLETE)])
    await synthesis.synthesize(synthesis.Writer(llm, "m", system), "q", [r])
    assert llm.calls[0]["messages"][0]["content"] == system


def test_the_orchestrator_rules_carry_a_no_advice_line() -> None:
    from agents.domain.persona import READ_ONLY_RULE

    assert READ_ONLY_RULE in prompts.SYNTHESIS_RULES and READ_ONLY_RULE in prompts.ENRICH_RULES


class _AlwaysCallsATool(_RecordingLLM):
    """Asks for a tool on every call, so only the iteration bound ends the data loop."""

    async def _create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        call = SimpleNamespace(id=f"t{len(self.calls)}", type="function",
                               function=SimpleNamespace(name="no_such_tool", arguments="{}"))
        msg = SimpleNamespace(content=None, tool_calls=[call])
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


@pytest.mark.parametrize("saved, rounds", [(1, 1), (3, 3), (None, 5)])
async def test_a_saved_max_iters_bounds_the_data_loop(saved, rounds) -> None:
    """P83: the saved bound replaces the spec's (5) for the data loop only."""
    llm = _AlwaysCallsATool()
    overrides = {"limmon": AgentOverride(max_iters=saved)} if saved else {}
    result = await run_agent(load_agent_module("limmon").build_spec(),
                             TurnRequest.build("Which limits are in breach?", overrides=overrides),
                             _ctx(llm))
    assert len(llm.calls) == rounds
    # Exhausted with nothing grounded: an honest limitation, never the OK greeting (P83).
    assert result.status == AgentStatus.FAILED and result.claims == []
    assert f"limit of {rounds} tool rounds" in result.limitations[-1]
    assert result.narrative is None


async def test_narration_keeps_its_own_bound(monkeypatch) -> None:
    """A saved max_iters bounds the data loop only; narration's tool loop keeps NARRATION_ITERS."""
    from agents._runtime import narration
    from agents._runtime.tool_loop import LoopOutcome

    seen: list[int] = []

    async def loop(llm: Any, *, model: str, messages: list[dict], spec: Any) -> LoopOutcome:
        seen.append(spec.max_iters)
        return LoopOutcome(text="narrated", messages=messages, exhausted=False)

    monkeypatch.setattr(narration, "run_tool_loop", loop)
    request = TurnRequest.build("q", overrides={"limmon": AgentOverride(max_iters=1)})
    await narration.narrate(load_agent_module("limmon").build_spec(), request,
                            _ctx(_RecordingLLM()), "m",
                            narration.Grounding(data={}, resolutions={}, warnings=[]), [])
    assert seen == [narration.NARRATION_ITERS]


class _ResolvesOnly(_RecordingLLM):
    """A normal first round — resolve the name — that a bound of 1 cuts off before any data."""

    async def _create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        call = SimpleNamespace(id="t1", type="function", function=SimpleNamespace(
            name="resolve_counterparty", arguments='{"name":"Acme"}'))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=None,
                                                                                 tool_calls=[call]))])


class _Resolver:
    def resolve(self, name: str) -> SimpleNamespace:
        return SimpleNamespace(status="resolved", counterparty_id="CP-0001", candidates=[])

    def display_name(self, cid: str) -> str:
        return "Demo Co"


async def test_a_bound_of_one_that_only_resolved_is_failed_not_a_greeting() -> None:
    """Grounding review of P83: a resolve-only first round must not read as 'nothing to report'."""
    llm = _ResolvesOnly()
    ctx = RunContext(correlation_id="o-1", llm=llm, default_model="m", gateway=_Gateway(),
                     resolver=_Resolver())
    result = await run_agent(load_agent_module("limmon").build_spec(),
                             TurnRequest.build("What is Acme's limit utilisation?",
                                               overrides={"limmon": AgentOverride(max_iters=1)}), ctx)
    assert result.status == AgentStatus.FAILED and result.claims == []
    assert "limit of 1 tool rounds" in result.limitations[-1]
    assert [t.tool for t in result.tool_calls] == ["resolve_counterparty"]


def test_an_exhausted_loop_that_grounded_something_is_partial() -> None:
    from chennai_platform.contracts import Claim, DataQuality

    from agents._runtime import harness
    from agents._runtime.guard import ToolFirstGuard
    from agents._runtime.spec import BuiltResult

    claim = Claim(text="x", source_system="lms", tool="limits.get_breaches", as_of_date="2026-03-31",
                  data_quality=DataQuality.COMPLETE)
    turn = harness._Turn(guard=ToolFirstGuard(), exhausted=True)
    cut = harness._cut_short(BuiltResult(AgentStatus.OK, claims=[claim]), turn, 2)
    assert cut.status == AgentStatus.PARTIAL and cut.claims == [claim]
    assert "may be incomplete" in cut.limitations[-1]
    done = harness._Turn(guard=ToolFirstGuard())
    assert harness._cut_short(BuiltResult(AgentStatus.OK, claims=[claim]), done, 2).status == AgentStatus.OK
