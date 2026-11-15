"""The one bounded tool loop (refactor plan T4.3, R-30).

Before this, the data loop, the calculator loop and the orchestrator's enrichment loop each
re-implemented the same machinery: call the model, append the assistant message, parse every tool
call's JSON arguments with a ``{}`` fallback, dispatch, append the tool message, and on running out
of iterations maybe ask once for the final answer.

What stays with the caller is deliberate. The loop records nothing: the code that makes a call
writes its ledger record (agents/CLAUDE.md rule 3), so each ``dispatch`` does. Calls are dispatched
**sequentially, in the order the model returned them** — trend claims are built by index over the
guard's recorded results, so that order is load-bearing (P45).
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Final

from chennai_platform.shared.llm import CallOptions, assistant_message_dict, chat_complete

#: Sent once, without tools, when a loop that finalizes runs out of iterations.
FINALIZE_PROMPT: Final = "Now write the final answer for the user."


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str                 # as the model sent it (OpenAI-safe, e.g. ``credit_risk__get_nse``)
    arguments: dict[str, Any]
    arguments_valid: bool     # False when the model's arguments were not a JSON object


Dispatch = Callable[[ToolCall], Awaitable[dict]]


@dataclass(frozen=True)
class LoopSpec:
    tools: list[dict] | None
    dispatch: Dispatch
    max_iters: int
    finalize_on_exhaustion: bool
    temperature: float = 0


@dataclass(frozen=True)
class LoopOutcome:
    text: str                 # the model's last text, stripped; "" when exhausted without finalizing
    messages: list[dict]
    exhausted: bool


def _parse(tc: Any) -> ToolCall:
    try:
        args = json.loads(tc.function.arguments or "{}")
    except json.JSONDecodeError:
        args = None
    valid = isinstance(args, dict)
    return ToolCall(id=tc.id, name=tc.function.name, arguments=args if valid else {},
                    arguments_valid=valid)


async def run_tool_loop(llm: Any, *, model: str, messages: list[dict], spec: LoopSpec) -> LoopOutcome:
    """Run the model with ``spec.tools`` until it answers without a tool call, or the budget ends.

    ``messages`` is extended in place (assistant and tool messages) and returned on the outcome.
    """
    options = CallOptions(tools=spec.tools, temperature=spec.temperature)
    for _ in range(spec.max_iters):
        msg = await chat_complete(llm, model=model, messages=messages, options=options)
        messages.append(assistant_message_dict(msg))
        tool_calls = getattr(msg, "tool_calls", None)
        if not tool_calls:
            return LoopOutcome(text=(msg.content or "").strip(), messages=messages, exhausted=False)
        for call in (_parse(tc) for tc in tool_calls):
            result = await spec.dispatch(call)
            messages.append({"role": "tool", "tool_call_id": call.id, "name": call.name,
                             "content": json.dumps(result, default=str)})
    if not spec.finalize_on_exhaustion:
        return LoopOutcome(text="", messages=messages, exhausted=True)
    msg = await chat_complete(llm, model=model,
                              messages=messages + [{"role": "user", "content": FINALIZE_PROMPT}],
                              options=CallOptions(temperature=spec.temperature))
    return LoopOutcome(text=(msg.content or "").strip(), messages=messages, exhausted=True)
