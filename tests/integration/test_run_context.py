"""RunContext and TurnRequest (refactor plan T4.1, R-35)."""

from __future__ import annotations

import dataclasses

import pytest
from chennai_platform.contracts.chat import ChatTurn

from agents._runtime import RegistryResolver
from agents._runtime.context import RunContext, TurnRequest


class _Gateway:
    async def list_tools(self, agent=None):
        return []

    async def invoke(self, tool_name, arguments, agent, correlation_id):
        raise AssertionError("not called")

    async def aclose(self):
        return None


def _ctx() -> RunContext:
    return RunContext(correlation_id="c", llm=object(), default_model="default-m",
                      gateway=_Gateway(), resolver=RegistryResolver())


def test_model_for_falls_back_to_the_default() -> None:
    req = TurnRequest.build("q", agent_models={"limmon": "other-m"})
    assert _ctx().model_for("limmon", req) == "other-m"
    assert _ctx().model_for("nse-stress", req) == "default-m"
    assert _ctx().model_for("nse-stress", TurnRequest("q")) == "default-m"


def test_both_are_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        _ctx().correlation_id = "x"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        TurnRequest("q").question = "x"  # type: ignore[misc]
    with pytest.raises(TypeError):
        TurnRequest.build("q", agent_models={"a": "b"}).agent_models["a"] = "c"  # type: ignore[index]


def test_history_dicts_become_chat_turns_with_todays_defaults() -> None:
    req = TurnRequest.build("q", history=[{"role": "assistant", "content": "hi"}, {}])
    assert req.history == (ChatTurn(role="assistant", content="hi"), ChatTurn(role="user", content=""))


def test_model_precedence_request_then_saved_edit_then_default() -> None:
    from chennai_platform.contracts import AgentOverride

    saved = {"limmon": AgentOverride(model="saved-m")}
    assert _ctx().model_for("limmon", TurnRequest.build("q", overrides=saved)) == "saved-m"
    both = TurnRequest.build("q", agent_models={"limmon": "request-m"}, overrides=saved)
    assert _ctx().model_for("limmon", both) == "request-m"
    assert _ctx().model_for("jira", TurnRequest.build("q", overrides=saved)) == "default-m"
    no_model = TurnRequest.build("q", overrides={"limmon": AgentOverride()})
    assert _ctx().model_for("limmon", no_model) == "default-m"


def test_with_resolved_carries_the_overrides() -> None:
    from chennai_platform.contracts import AgentOverride

    req = TurnRequest.build("q", overrides={"limmon": AgentOverride(model="m")})
    assert req.with_resolved({}).override_for("limmon") == AgentOverride(model="m")
    assert req.override_for("jira") is None
