"""The one chat-completions call site (refactor plan T4.2, R-14).

Every LLM request in the agent layer, the API and the evaluator goes through ``chat_complete``, so
the per-model quirks (P50) are applied by construction. What is NOT sent matters as much as what is:
an absent option must not appear as ``None``, because a provider can reject an unexpected key.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from chennai_platform.shared.llm import (
    CallOptions,
    assistant_message_dict,
    chat_complete,
    model_call_kwargs,
    parse_json_reply,
)
from pydantic import BaseModel

LUNA, NANO = "gpt-5.6-luna", "gpt-5.4-nano"
MESSAGES = [{"role": "user", "content": "hi"}]
TOOLS = [{"type": "function", "function": {"name": "calculate", "parameters": {"type": "object"}}}]


class _Recorder:
    def __init__(self, content: str = "ok", hang: bool = False) -> None:
        self.kwargs: dict = {}
        self._content, self._hang = content, hang
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.kwargs = kwargs
        if self._hang:
            await asyncio.Event().wait()
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=self._content, tool_calls=None))])


def _call(model: str, options: CallOptions | None = None, content: str = "ok") -> dict:
    rec = _Recorder(content)
    asyncio.run(chat_complete(rec, model=model, messages=MESSAGES, options=options or CallOptions()))
    return rec.kwargs


def test_the_message_is_returned() -> None:
    rec = _Recorder("hello")
    msg = asyncio.run(chat_complete(rec, model=NANO, messages=MESSAGES))
    assert msg.content == "hello"


def test_a_listed_models_kwargs_are_forwarded() -> None:
    assert model_call_kwargs(LUNA), "config/models.toml must still list Luna's quirk"
    sent = _call(LUNA, CallOptions(tools=TOOLS))
    for key, value in model_call_kwargs(LUNA).items():
        assert sent[key] == value


def test_an_unlisted_model_gets_exactly_the_base_kwargs() -> None:
    assert _call(NANO) == {"model": NANO, "temperature": 0, "messages": MESSAGES}


def test_no_tools_sends_no_tool_choice_and_tools_send_auto() -> None:
    assert "tools" not in _call(NANO) and "tool_choice" not in _call(NANO)
    sent = _call(NANO, CallOptions(tools=TOOLS))
    assert sent["tools"] == TOOLS and sent["tool_choice"] == "auto"


def test_json_mode_and_extra_body() -> None:
    sent = _call(NANO, CallOptions(json_mode=True, extra_body={"reasoning": {"effort": "low"}},
                                   temperature=0.3))
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["extra_body"] == {"reasoning": {"effort": "low"}}
    assert sent["temperature"] == 0.3
    assert "response_format" not in _call(NANO) and "extra_body" not in _call(NANO)


def test_cancellation_propagates() -> None:
    """Review focus 5: a client Stop must surface as CancelledError, never as a fake answer."""
    async def run():
        task = asyncio.create_task(chat_complete(_Recorder(hang=True), model=NANO, messages=MESSAGES))
        await asyncio.sleep(0.01)
        task.cancel()
        await task

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run())


class _Reply(BaseModel):
    kind: str | None = None


@pytest.mark.parametrize(("content", "expected"), [
    ('{"kind": "data"}', "data"), ("{}", None), (None, None)])
def test_parse_json_reply_validates(content, expected) -> None:
    assert parse_json_reply(SimpleNamespace(content=content), _Reply).kind == expected


@pytest.mark.parametrize("content", ["not json", "[1, 2]", '{"kind": 5}'])
def test_parse_json_reply_is_none_on_any_failure(content) -> None:
    assert parse_json_reply(SimpleNamespace(content=content), _Reply) is None


def test_parse_json_reply_can_keep_the_exception_type() -> None:
    import json

    with pytest.raises(json.JSONDecodeError):
        parse_json_reply(SimpleNamespace(content="not json"), _Reply, raise_errors=True)


def test_assistant_message_dict() -> None:
    tc = SimpleNamespace(id="t1", function=SimpleNamespace(name="calculate", arguments="{}"))
    assert assistant_message_dict(SimpleNamespace(content=None, tool_calls=[tc])) == {
        "role": "assistant", "content": "",
        "tool_calls": [{"id": "t1", "type": "function",
                        "function": {"name": "calculate", "arguments": "{}"}}]}
    assert assistant_message_dict(SimpleNamespace(content="x", tool_calls=None)) == {
        "role": "assistant", "content": "x"}
