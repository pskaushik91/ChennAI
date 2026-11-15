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
