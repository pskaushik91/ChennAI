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

QUIRKED, PLAIN = "quirked-test-model", "meta/muse-ember-1.1"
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
    msg = asyncio.run(chat_complete(rec, model=PLAIN, messages=MESSAGES))
    assert msg.content == "hello"


def test_a_listed_models_kwargs_are_forwarded(monkeypatch) -> None:
    # No committed model has a quirk today (P85), so the table is injected.
    from chennai_platform.shared import llm as llm_module
    monkeypatch.setattr(llm_module, "model_call_kwargs_table",
                        lambda: {QUIRKED: {"reasoning_effort": "none"}})
    sent = _call(QUIRKED, CallOptions(tools=TOOLS))
    for key, value in model_call_kwargs(QUIRKED).items():
        assert sent[key] == value
    assert sent["reasoning_effort"] == "none"


def test_an_unlisted_model_gets_exactly_the_base_kwargs() -> None:
    assert _call(PLAIN) == {"model": PLAIN, "temperature": 0, "messages": MESSAGES}


def test_no_tools_sends_no_tool_choice_and_tools_send_auto() -> None:
    assert "tools" not in _call(PLAIN) and "tool_choice" not in _call(PLAIN)
    sent = _call(PLAIN, CallOptions(tools=TOOLS))
    assert sent["tools"] == TOOLS and sent["tool_choice"] == "auto"


def test_json_mode_and_extra_body() -> None:
    sent = _call(PLAIN, CallOptions(json_mode=True, extra_body={"reasoning": {"effort": "low"}},
                                   temperature=0.3))
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["extra_body"] == {"reasoning": {"effort": "low"}}
    assert sent["temperature"] == 0.3
    assert "response_format" not in _call(PLAIN) and "extra_body" not in _call(PLAIN)


def test_cancellation_propagates() -> None:
    """Review focus 5: a client Stop must surface as CancelledError, never as a fake answer."""
    async def run():
        task = asyncio.create_task(chat_complete(_Recorder(hang=True), model=PLAIN, messages=MESSAGES))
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
