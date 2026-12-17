"""The per-call cost meter behind the per-conversation API cost (P86).

Deterministic, no network: a recorder stands in for the client. Cost comes only from the
provider's ``usage.cost``; anything the provider did not price is counted as unreported, never
as zero.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from chennai_platform.shared.llm import chat_complete
from chennai_platform.shared.usage import ModelTally, current_meter, metering

MESSAGES = [{"role": "user", "content": "hi"}]


class _Client:
    def __init__(self, cost=None, usage=True, hang=False):
        self._cost, self._usage, self._hang = cost, usage, hang
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **_kwargs):
        if self._hang:
            await asyncio.Event().wait()
        usage = SimpleNamespace(cost=self._cost) if self._usage else None
        return SimpleNamespace(usage=usage, choices=[SimpleNamespace(
            message=SimpleNamespace(content="ok", tool_calls=None))])


def _run(coro):
    return asyncio.run(coro)


def test_reported_cost_is_summed_per_requested_model():
    async def go():
        with metering() as meter:
            await chat_complete(_Client(0.001), model="m-a", messages=MESSAGES)
            await chat_complete(_Client(0.002), model="m-a", messages=MESSAGES)
            await chat_complete(_Client(0.0005), model="m-b", messages=MESSAGES)
        return meter.tallies()
    tallies = _run(go())
    assert tallies["m-a"] == ModelTally(usd=pytest.approx(0.003), calls=2, unreported=0)
    assert tallies["m-b"] == ModelTally(usd=pytest.approx(0.0005), calls=1, unreported=0)


@pytest.mark.parametrize("client", [_Client(cost=None), _Client(usage=False)])
def test_a_call_without_a_reported_cost_is_unreported_not_free(client):
    async def go():
        with metering() as meter:
            await chat_complete(client, model="m", messages=MESSAGES)
        return meter.tallies()
    assert _run(go())["m"] == ModelTally(usd=0.0, calls=1, unreported=1)


def test_a_call_cancelled_in_flight_counts_as_unreported():
    # A Stop cancels the turn mid-call: the provider may still bill it, so it is not "complete".
    async def go():
        with metering() as meter:
            task = asyncio.create_task(chat_complete(_Client(hang=True), model="m", messages=MESSAGES))
            await asyncio.sleep(0)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        return meter.tallies()
    assert _run(go())["m"] == ModelTally(usd=0.0, calls=1, unreported=1)


def test_parallel_tasks_under_one_meter_all_count():
    async def go():
        with metering() as meter:
            await asyncio.gather(*(chat_complete(_Client(0.001), model="m", messages=MESSAGES)
                                   for _ in range(5)))
        return meter.tallies()
    tallies = _run(go())
    assert tallies["m"].calls == 5 and tallies["m"].usd == pytest.approx(0.005)


def test_no_meter_is_a_no_op_and_metering_restores_the_outer_state():
    async def go():
        assert current_meter() is None
        await chat_complete(_Client(0.001), model="m", messages=MESSAGES)  # must not raise
        with metering() as meter:
            assert current_meter() is meter
        assert current_meter() is None
    _run(go())


def test_a_non_numeric_cost_is_unreported():
    async def go():
        with metering() as meter:
            await chat_complete(_Client("free"), model="m", messages=MESSAGES)
        return meter.tallies()
    assert _run(go())["m"].unreported == 1
