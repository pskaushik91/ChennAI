"""Per-conversation API cost through ``handle_chat`` (P86).

No stack, no network: a priced client double stands in for the provider and a real
ConversationMemory on a tmp file holds the running totals. The agent turn itself is stubbed to
make a known set of priced calls, because what is under test is the accounting around it — every
call in the turn (fact extraction, agents, evaluator) is metered, the total survives a Stop, and a
memory failure never blocks the answer.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from api_app import chat_service
from chennai_platform.contracts import ChatRequest, ChatResponse
from chennai_platform.shared.llm import chat_complete
from chennai_platform.shared.usage import ModelTally

from memory import ConversationMemory

pytestmark = pytest.mark.anyio
MSG = [{"role": "user", "content": "hi"}]


class _Priced:
    """A client double whose every response reports ``cost`` in usage, like OpenRouter."""

    def __init__(self, cost: float | None, hang: bool = False) -> None:
        self._cost, self._hang = cost, hang
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **_kwargs):
        if self._hang:
            await asyncio.Event().wait()
        return SimpleNamespace(usage=SimpleNamespace(cost=self._cost), choices=[SimpleNamespace(
            message=SimpleNamespace(content="{}", tool_calls=None))])


class _Runtime:
    """Answering calls on two models, run in parallel like the specialist fan-out, then the
    evaluator on a third."""

    def __init__(self, hang: bool = False) -> None:
        self.llm, self.model, self.hang = _Priced(0.001), "answer-model", hang

    async def run_turn(self, *_args, **_kwargs):
        await asyncio.gather(chat_complete(self.llm, model="answer-model", messages=MSG),
                             chat_complete(_Priced(0.004), model="alt-model", messages=MSG))
        if self.hang:
            await chat_complete(_Priced(None, hang=True), model="answer-model", messages=MSG)
        await chat_complete(_Priced(0.0005), model="evaluator-model", messages=MSG)
        return SimpleNamespace(agents_consulted=[])


@pytest.fixture()
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_service, "link_entities", lambda _rt, _m: [])
    monkeypatch.setattr(chat_service, "result_to_chat",
                        lambda _r, agent_config=None: ChatResponse(message_markdown="ok",
                                                                   correlation_id="cid"))
    mem = ConversationMemory(db_path=tmp_path / "m.db")
    try:
        yield SimpleNamespace(runtime=_Runtime(), memory=mem, agent_config=None)
    finally:
        mem.close()


def _ask(state, conversation_id: str | None = "conv-1"):
    body = ChatRequest(message="Hi, I am Priya. What is the NSE for Goldman?", conversation_id=conversation_id)
    return chat_service.handle_chat(state, body, "cid", {})


async def test_every_call_in_the_turn_is_counted_including_fact_extraction(state):
    resp = await _ask(state)
    cost = resp.conversation_cost
    # fact extraction (answer-model, 0.001) + answer-model 0.001 + alt-model 0.004 + evaluator 0.0005
    assert cost.total_usd == pytest.approx(0.0065)
    assert cost.complete is True
    by = {m.model: (m.usd, m.calls) for m in cost.by_model}
    assert by == {"answer-model": (pytest.approx(0.002), 2), "alt-model": (pytest.approx(0.004), 1),
                  "evaluator-model": (pytest.approx(0.0005), 1)}
    assert [m.model for m in cost.by_model] == ["alt-model", "answer-model", "evaluator-model"]


async def test_the_total_keeps_growing_across_turns(state):
    first = (await _ask(state)).conversation_cost.total_usd
    second = (await _ask(state)).conversation_cost.total_usd
    assert second == pytest.approx(2 * first)
    assert (await _ask(state, "conv-2")).conversation_cost.total_usd == pytest.approx(first)


async def test_a_stopped_turn_is_still_recorded_and_marked_incomplete(state):
    state.runtime.hang = True
    task = asyncio.create_task(_ask(state))
    for _ in range(20):
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    stored = state.memory.costs("conv-1")
    assert stored["alt-model"] == ModelTally(pytest.approx(0.004), 1, 0)
    assert stored["answer-model"].unreported == 1  # the call in flight when Stop landed
    state.runtime.hang = False
    after = (await _ask(state)).conversation_cost
    assert after.total_usd == pytest.approx(0.006 + 0.0065)
    assert after.complete is False


async def test_a_memory_failure_answers_without_a_total(state, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("store down")
    monkeypatch.setattr(state.memory, "add_costs", boom)
    resp = await _ask(state)
    assert resp.message_markdown == "ok" and resp.conversation_cost is None


async def test_no_memory_means_no_conversation_total(state):
    state.memory = None
    assert (await _ask(state)).conversation_cost is None


async def test_without_a_conversation_id_the_turn_is_the_conversation(state):
    cost = (await _ask(state, conversation_id=None)).conversation_cost
    assert cost.total_usd == pytest.approx(0.0065)


async def test_an_internal_error_still_carries_the_cost_so_far(state, monkeypatch):
    async def explode(*_a, **_k):
        await chat_complete(_Priced(0.003), model="answer-model", messages=MSG)
        raise RuntimeError("agent bug")
    monkeypatch.setattr(state.runtime, "run_turn", explode)
    resp = await _ask(state)
    assert resp.error_state is not None
    assert resp.conversation_cost.total_usd == pytest.approx(0.004)
