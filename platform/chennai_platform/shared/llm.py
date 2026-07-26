"""The single OpenAI-compatible LLM client factory for the whole POC.

No hard-coded provider endpoint or key; everything comes from ``load_config()``.
A deterministic test double can be injected wherever an LLM client is consumed
(agents accept a client object), so non-live tests never call the network.
"""

from __future__ import annotations

import os
from typing import Optional

from openai import AsyncOpenAI, OpenAI

from .config import Config, load_config

# Per-request bound on a single LLM call. The SDK's own default is 600s, which is far longer
# than any legitimate call here (a whole specialist turn is ~20s) and lets one stalled provider
# request consume an entire specialist timeout — observed once as a 15-minute hang before this
# bound existed. Retries stay at the SDK default, so the worst case is bounded and honest:
# a genuinely stuck call now surfaces as a limitation instead of a hang (P45).
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "60"))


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


def get_async_llm_client(config: Optional[Config] = None) -> AsyncOpenAI:
    """Async twin of :func:`get_llm_client`, same config path and same rules (P45).

    The agent runtime and orchestrator run specialists concurrently, so every LLM call on
    that path must be awaitable. This does not weaken the single-factory rule: config is
    still read in exactly one place and no endpoint or key is ever hard-coded.
    """
    return AsyncOpenAI(**_client_kwargs(config))
