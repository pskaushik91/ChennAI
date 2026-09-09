"""The single OpenAI-compatible LLM client factory for the whole platform.

No hard-coded provider endpoint or key; everything comes from ``load_config()``.
A deterministic test double can be injected wherever an LLM client is consumed
(agents accept a client object), so non-live tests never call the network.
"""

from __future__ import annotations

import os
from typing import Optional

from openai import AsyncOpenAI, OpenAI

from .config import MODEL_CALL_KWARGS as _CONFIG_MODEL_CALL_KWARGS
from .config import Config, load_config

# Per-request bound on a single LLM call. The SDK's own default is 600s, which is far longer
# than any legitimate call here (a whole specialist turn is ~20s) and lets one stalled provider
# request consume an entire specialist timeout — observed once as a 15-minute hang before this
# bound existed. Retries stay at the SDK default, so the worst case is bounded and honest:
# a genuinely stuck call now surfaces as a limitation instead of a hang (P45).
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "60"))


# Per-model provider quirks, applied at every ``chat.completions.create()`` call site (P50).
#
# ``gpt-5.6-luna`` refuses function tools on /v1/chat/completions unless reasoning is explicitly
# switched off. The provider's own words:
#
#   "Function tools with reasoning_effort are not supported for gpt-5.6-luna in
#    /v1/chat/completions. To use function tools, use /v1/responses or set reasoning_effort
#    to 'none'."
#
# Three details worth keeping written down, because none of them are guessable:
#   * the error fires even when ``reasoning_effort`` is NOT sent — Luna's default effort is
#     non-none, so the plain call the rest of this repo makes is already rejected;
#   * ``"low"`` is rejected too; only ``"none"`` is accepted;
#   * every deterministic test here uses a doubled LLM, so nothing catches this offline. The
#     guard rails are ``tests/integration/test_model_selection_luna.py`` (kwargs are actually
#     sent) and ``make model-check`` (the provider still behaves this way).
#
# Applied unconditionally for Luna rather than only on tool-bearing calls: verified safe both ways,
# and one call site (``orchestrator._enrich``) passes tools only sometimes, so a tools-conditional
# rule would make a single function behave two different ways.
#
# This is an allow-list-scoped capability fact, the same sanctioned category as ALLOWED_MODELS —
# NOT a model default, which still comes only from OPENAI_MODEL. Keep it out of any config dump.
#: Re-exported from .config, which reads it from `config/models.toml` (P61). Kept importable from
#: here because every call site already imports it beside the client factories.
MODEL_CALL_KWARGS = _CONFIG_MODEL_CALL_KWARGS


def model_call_kwargs(model: str) -> dict[str, object]:
    """Extra ``create()`` kwargs required by ``model``, or ``{}`` if it needs none.

    Returns a fresh dict so a caller cannot mutate the table. Unknown models — including whatever
    ``OPENAI_MODEL`` is set to — get ``{}``, so adding this to a call site is behaviour-preserving
    for every model but the ones listed above.
    """
    return dict(MODEL_CALL_KWARGS.get(model, {}))


def _client_kwargs(config: Optional[Config]) -> dict[str, object]:
    cfg = config or load_config()
    kwargs: dict[str, object] = {"api_key": cfg.openai_api_key, "timeout": LLM_TIMEOUT_SECONDS}
    if cfg.openai_base_url:
        kwargs["base_url"] = cfg.openai_base_url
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

    Its model is NOT added to ``ALLOWED_MODELS``: that set is probed against the default client by
    ``scripts/live_model_check.py`` and is the per-agent selection the UI offers, neither of which
    applies here.
    """
    cfg = config or load_config()
    if not cfg.evaluator_enabled:
        return None
    kwargs: dict[str, object] = {
        "api_key": cfg.evaluator_api_key,
        "timeout": LLM_TIMEOUT_SECONDS,
    }
    if cfg.evaluator_base_url:
        kwargs["base_url"] = cfg.evaluator_base_url
    return AsyncOpenAI(**kwargs)


def get_async_llm_client(config: Optional[Config] = None) -> AsyncOpenAI:
    """Async twin of :func:`get_llm_client`, same config path and same rules (P45).

    The agent runtime and orchestrator run specialists concurrently, so every LLM call on
    that path must be awaitable. This does not weaken the single-factory rule: config is
    still read in exactly one place and no endpoint or key is ever hard-coded.
    """
    return AsyncOpenAI(**_client_kwargs(config))
