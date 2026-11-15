"""The one bounded tool loop (refactor plan T4.3; review focus 4).

The data loop, the calculator loop and the enrichment loop now share ``run_tool_loop``. What each
used to get right by hand is pinned here once: unparseable arguments still dispatch (so the ledger
records the call), calls dispatch strictly in model order and one at a time (P45), and running out
of iterations either finalizes with exactly one tool-less call or returns ``""``.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

from agents._runtime.tool_loop import FINALIZE_PROMPT, LoopSpec, ToolCall, run_tool_loop

TOOLS = [{"type": "function", "function": {"name": "t", "parameters": {"type": "object"}}}]


def _tc(i: int, args: str) -> SimpleNamespace:
    return SimpleNamespace(id=f"c{i}", type="function", function=SimpleNamespace(name="t", arguments=args))


class _LLM:
    """Replies from a script; records every request's kwargs."""

    def __init__(self, script: list[SimpleNamespace]) -> None:
        self.script, self.requests = list(script), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.requests.append(kwargs)
        msg = self.script.pop(0) if self.script else SimpleNamespace(content="final", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _calls(*args: str) -> SimpleNamespace:
    return SimpleNamespace(content=None, tool_calls=[_tc(i, a) for i, a in enumerate(args)])


def _run(llm: _LLM, spec: LoopSpec):
    return asyncio.run(run_tool_loop(llm, model="m", messages=[{"role": "user", "content": "q"}], spec=spec))


def test_unparseable_arguments_still_dispatch_once_as_invalid() -> None:
    seen: list[ToolCall] = []

    async def dispatch(call: ToolCall) -> dict:
        seen.append(call)
        return {"ok": True}

    _run(_LLM([_calls("{not json", "[1, 2]"), SimpleNamespace(content="done", tool_calls=None)]),
         LoopSpec(tools=TOOLS, dispatch=dispatch, max_iters=3, finalize_on_exhaustion=False))
    assert [(c.arguments, c.arguments_valid) for c in seen] == [({}, False), ({}, False)]


def test_calls_dispatch_in_model_order_one_at_a_time() -> None:
    log: list[str] = []
    active = 0

    async def dispatch(call: ToolCall) -> dict:
        nonlocal active
        active += 1
        assert active == 1, "dispatches overlapped"
        log.append(f"start {call.arguments['n']}")
        await asyncio.sleep(0.01 * (3 - call.arguments["n"]))  # later calls would finish first
        log.append(f"end {call.arguments['n']}")
        active -= 1
        return {"n": call.arguments["n"]}

    out = _run(_LLM([_calls(*(json.dumps({"n": n}) for n in range(3)))]),
               LoopSpec(tools=TOOLS, dispatch=dispatch, max_iters=2, finalize_on_exhaustion=False))
    assert log == ["start 0", "end 0", "start 1", "end 1", "start 2", "end 2"]
    tool_msgs = [m for m in out.messages if m["role"] == "tool"]
    assert [json.loads(m["content"])["n"] for m in tool_msgs] == [0, 1, 2]


async def _ok(call: ToolCall) -> dict:
    return {"ok": True}


def test_exhaustion_with_finalize_makes_exactly_one_more_tool_less_call() -> None:
    llm = _LLM([_calls("{}"), _calls("{}"), SimpleNamespace(content=" answer ", tool_calls=None)])
    out = _run(llm, LoopSpec(tools=TOOLS, dispatch=_ok, max_iters=2, finalize_on_exhaustion=True))
    assert len(llm.requests) == 3
    last = llm.requests[-1]
    assert "tools" not in last and "tool_choice" not in last
    assert last["messages"][-1] == {"role": "user", "content": FINALIZE_PROMPT}
    assert out.exhausted and out.text == "answer"


def test_exhaustion_without_finalize_returns_empty_text() -> None:
    llm = _LLM([_calls("{}"), _calls("{}")])
    out = _run(llm, LoopSpec(tools=TOOLS, dispatch=_ok, max_iters=2, finalize_on_exhaustion=False))
    assert len(llm.requests) == 2 and out.exhausted and out.text == ""


def test_a_text_reply_ends_the_loop() -> None:
    llm = _LLM([SimpleNamespace(content="  hi  ", tool_calls=None)])
    out = _run(llm, LoopSpec(tools=TOOLS, dispatch=_ok, max_iters=5, finalize_on_exhaustion=True))
    assert len(llm.requests) == 1 and not out.exhausted and out.text == "hi"
    assert llm.requests[0]["tool_choice"] == "auto"
