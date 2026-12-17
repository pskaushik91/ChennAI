"""The single OpenAI-compatible LLM client factory for the whole platform.

No hard-coded provider endpoint or key; everything comes from ``load_config()``.
A deterministic test double can be injected wherever an LLM client is consumed
(agents accept a client object), so non-live tests never call the network.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Optional, TypeVar

from openai import APIStatusError, AsyncOpenAI, OpenAI
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from .config import Config, load_config, model_call_kwargs_table
from .usage import current_meter, reported_cost

# Per-request bound on a single LLM call: `Config.timeout_seconds` (`LLM_TIMEOUT_SECONDS`, default
# 60 in config/services.toml). The SDK's own default is 600s, which is far longer than any
# legitimate call here (a whole specialist turn is ~20s) and lets one stalled provider request
# consume an entire specialist timeout — observed once as a 15-minute hang before this bound
# existed. Retries stay at the SDK default, so the worst case is bounded and honest: a genuinely
# stuck call now surfaces as a limitation instead of a hang (P45).


# Per-model provider quirks, applied by ``chat_complete`` to every request (P50; one call site since T4.2).
#
# The table is ``[selectable.call_kwargs]`` in ``config/models.toml`` (P61), read per call (T1.2).
# It holds facts about an endpoint, never preferences, and is EMPTY today: both selectable models
# (``meta/muse-ember-1.1``, ``openai/gpt-6-luna``) drive function tools on OpenRouter with no
# extra parameter (P85). Why the mechanism stays:
#
#   * P50's ``gpt-5.6-luna`` refused function tools on /v1/chat/completions unless
#     ``reasoning_effort="none"`` was sent — even when the parameter was omitted — and nothing
#     offline could catch it, because every deterministic test uses a doubled LLM;
#   * the opposite failure exists too: ``meta/muse-ember-1.1`` makes reasoning mandatory and
#     refuses ``"none"`` with a 400, so a quirk must never be applied as a blanket default.
#
# The guard rails are ``tests/integration/test_model_selection.py`` (kwargs are actually sent, via
# an injected table) and ``make model-check`` (the provider still behaves as the table says).
# This is an allow-list-scoped capability fact, the same sanctioned category as allowed_models() —
# NOT a model default, which still comes only from OPENAI_MODEL. Keep it out of any config dump.


def model_call_kwargs(model: str) -> dict[str, object]:
    """Extra ``create()`` kwargs required by ``model``, or ``{}`` if it needs none.

    Returns a fresh dict so a caller cannot mutate the table. Unknown models — including whatever
    ``OPENAI_MODEL`` is set to — get ``{}``, so adding this to a call site is behaviour-preserving
    for every model but the ones listed above.
    """
    return dict(model_call_kwargs_table().get(model, {}))


def _client_kwargs(config: Optional[Config], *, evaluator: bool = False) -> dict[str, object]:
    """Constructor kwargs for the default client, or (``evaluator=True``) the evaluator's."""
    cfg = config or load_config()
    key, base_url = ((cfg.evaluator_api_key, cfg.evaluator_base_url) if evaluator
                     else (cfg.openai_api_key, cfg.openai_base_url))
    kwargs: dict[str, object] = {"api_key": key, "timeout": cfg.timeout_seconds}
    if base_url:
        kwargs["base_url"] = base_url
    return kwargs


def get_llm_client(config: Optional[Config] = None) -> OpenAI:
    """Return an OpenAI-compatible client built solely from config.

    ``base_url`` is passed only when configured, so the default OpenAI endpoint is
    used otherwise. The configured model is read by callers from ``config.openai_model``.

    Synchronous: for batch/CLI callers with no event loop (e.g. Atlatica ingestion).
    The agent layer uses :func:`get_async_llm_client` instead.
    """
    return OpenAI(**_client_kwargs(config))


def get_evaluator_client(config: Optional[Config] = None) -> Optional[AsyncOpenAI]:
    """The grounding evaluator's client (P58), or ``None`` when it is not configured.

    A separate client, not a separate model string: the evaluator answers on a different provider
    from the one that produced the answer, so ``EVALUATOR_*`` carries its own key and base URL.
    Returning ``None`` rather than raising is deliberate — the evaluator is advisory, and an
    unconfigured one must leave every answer exactly as it was.

    Its model is NOT added to ``allowed_models()``: that set is probed against the default client by
    ``scripts/live_model_check.py`` and is the per-agent selection the UI offers, neither of which
    applies here.
    """
    cfg = config or load_config()
    if not cfg.evaluator_enabled:
        return None
    return AsyncOpenAI(**_client_kwargs(cfg, evaluator=True))


def get_async_llm_client(config: Optional[Config] = None) -> AsyncOpenAI:
    """Async twin of :func:`get_llm_client`, same config path and same rules (P45).

    The agent runtime and orchestrator run specialists concurrently, so every LLM call on
    that path must be awaitable. This does not weaken the single-factory rule: config is
    still read in exactly one place and no endpoint or key is ever hard-coded.
    """
    return AsyncOpenAI(**_client_kwargs(config))


# ---- The one chat-completions call site (refactor plan T4.2, R-14) -------------------------------
# Every `chat.completions.create()` in the agent layer, the API and the evaluator goes through
# `chat_complete`, so the per-model quirks above are applied by construction rather than by each
# caller remembering to splat them (P50). Test doubles still implement `chat.completions.create`.


@dataclass(frozen=True)
class CallOptions:
    """What varies between calls. An absent option is not sent at all — never sent as ``None``."""

    tools: Optional[list[dict]] = None     # function tools; `tool_choice="auto"` is sent iff present
    json_mode: bool = False                # response_format={"type": "json_object"}
    temperature: float = 0
    extra_body: Optional[dict] = None      # provider extensions (e.g. the evaluator's reasoning effort)


_DEFAULT_OPTIONS = CallOptions()


async def chat_complete(client: Any, *, model: str, messages: list[dict],
                        options: CallOptions = _DEFAULT_OPTIONS) -> Any:
    """One chat completion; returns ``choices[0].message``. Cancellation propagates untouched."""
    kwargs: dict[str, Any] = {"model": model, "temperature": options.temperature, "messages": messages}
    if options.json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    if options.tools:
        kwargs["tools"] = options.tools
        kwargs["tool_choice"] = "auto"
    kwargs.update(model_call_kwargs(model))
    if options.extra_body:
        kwargs["extra_body"] = options.extra_body
    meter = current_meter()
    try:
        resp = await client.chat.completions.create(**kwargs)
    except BaseException as exc:
        # A call cancelled (Stop) or timed out in flight may still be billed: count it as
        # unreported. A provider error response (4xx/5xx) is not billed, so it is not counted.
        if meter is not None and not isinstance(exc, APIStatusError):
            meter.record(model, None)
        raise
    if meter is not None:
        meter.record(model, reported_cost(resp))  # P86 — the requested name, not the echo
    return resp.choices[0].message


T = TypeVar("T", bound=BaseModel)


def parse_json_reply(message: Any, schema: type[T], *, raise_errors: bool = False) -> Optional[T]:
    """A JSON-mode reply validated into ``schema``; ``None`` on any failure (or raise, if asked).

    ``raise_errors`` lets a caller that reports *why* parsing failed keep today's exception type —
    ``json.JSONDecodeError`` for non-JSON — instead of a generic ``None``.
    """
    try:
        return schema.model_validate(json.loads(getattr(message, "content", None) or "{}"))
    except (ValueError, PydanticValidationError):
        if raise_errors:
            raise
        return None


def assistant_message_dict(message: Any) -> dict:
    """An assistant message (with any tool calls) as a messages-list dict, for the next request."""
    out: dict[str, Any] = {"role": "assistant", "content": message.content or ""}
    if getattr(message, "tool_calls", None):
        out["tool_calls"] = [
            {"id": tc.id, "type": "function",
             "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
            for tc in message.tool_calls
        ]
    return out
