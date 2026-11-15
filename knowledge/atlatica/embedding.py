"""The one Atlatica embedder (refactor plan T2.5, R-28): shared by ingestion and retrieval.

RAGi (P26): when ``OPENAI_EMBED_MODEL`` is configured, text is embedded through the shared
OpenAI-compatible client. Unconfigured, or the client cannot be built, means ``None`` — the
deterministic lexical baseline serves every query and the graph is built without vectors.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Optional

from chennai_platform.observability import get_logger

logger = get_logger("atlatica")

# embedder(texts) -> list of vectors; None disables embeddings (lexical-only)
Embedder = Optional[Callable[[list[str]], list[list[float]]]]


def default_embedder() -> Embedder:
    """Embedder from the shared client iff OPENAI_EMBED_MODEL is configured (P26)."""
    try:
        from chennai_platform.shared import load_config  # noqa: PLC0415 — config is read lazily
        from chennai_platform.shared.llm import get_llm_client  # noqa: PLC0415

        cfg = load_config()
        if not cfg.openai_embed_model:
            return None
        client = get_llm_client(cfg)
        model = cfg.openai_embed_model

        def embed(texts: list[str]) -> list[list[float]]:
            resp = client.embeddings.create(model=model, input=texts)
            return [d.embedding for d in resp.data]

        return embed
    except Exception as e:  # noqa: BLE001 — no config / no key -> lexical-only, never a crash
        # BUG-12: a silently lexical-only graph is invisible without this line. Type only: the
        # message could carry configuration detail.
        logger.info("embedder unavailable, falling back to lexical-only: %s", type(e).__name__)
        return None
