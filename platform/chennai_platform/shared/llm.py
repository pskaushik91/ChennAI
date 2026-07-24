"""The single OpenAI-compatible LLM client factory for the whole POC.

No hard-coded provider endpoint or key; everything comes from ``load_config()``.
A deterministic test double can be injected wherever an LLM client is consumed
(agents accept a client object), so non-live tests never call the network.
"""

from __future__ import annotations

from typing import Optional

from openai import OpenAI

from .config import Config, load_config


def get_llm_client(config: Optional[Config] = None) -> OpenAI:
    """Return an OpenAI-compatible client built solely from config.

    ``base_url`` is passed only when configured, so the default OpenAI endpoint is
    used otherwise. The configured model is read by callers from ``config.openai_model``.
    """
    cfg = config or load_config()
    kwargs: dict[str, object] = {"api_key": cfg.openai_api_key}
    if cfg.openai_base_url:
        kwargs["base_url"] = cfg.openai_base_url
    return OpenAI(**kwargs)
