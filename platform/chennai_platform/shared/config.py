"""Environment/config loading. Reads process env, falling back to ChennAI/.env.

Secrets are never stored in dumpable module-level globals and never appear in errors —
a failure names the missing variable, never its value.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# ChennAI/.env lives at the repo root: shared -> chennai_platform -> platform -> ChennAI
_REPO_ROOT = Path(__file__).resolve().parents[3]
_ENV_PATH = _REPO_ROOT / ".env"


# Phase 3 (P29): the fixed set of models the UI may select per agent. Enforced at the
# API boundary (a disallowed model -> VALIDATION_ERROR); the contract stays transport-neutral.
# P50 replaced gpt-5.4-mini with gpt-5.6-luna. Any model added here must also be checked against
# `model_call_kwargs()` in .llm — Luna, for one, cannot call tools without a per-model parameter.
ALLOWED_MODELS: frozenset[str] = frozenset({"gpt-5.4-nano", "gpt-5.6-luna"})


@dataclass(frozen=True)
class Config:
    """Resolved LLM configuration. ``__repr__`` intentionally omits secret values."""

    openai_api_key: str
    openai_model: str
    openai_base_url: Optional[str] = None
    # Phase 3 (P26): optional embeddings model for RAGi. Absent -> lexical-only retrieval.
    openai_embed_model: Optional[str] = None

    def __repr__(self) -> str:  # never leak the key or model via repr/logs
        return f"Config(openai_model=<redacted>, openai_base_url={self.openai_base_url!r})"


def load_config() -> Config:
    """Load required LLM config from process env, falling back to ChennAI/.env.

    Raises ``RuntimeError`` naming any missing required variable (never its value).
    Process env always wins over the .env file (``load_dotenv`` does not override).
    """
    if _ENV_PATH.exists():
        load_dotenv(_ENV_PATH, override=False)

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    model = os.environ.get("OPENAI_MODEL", "").strip()
    base_url = os.environ.get("OPENAI_BASE_URL", "").strip() or None
    embed_model = os.environ.get("OPENAI_EMBED_MODEL", "").strip() or None

    missing = [
        name
        for name, value in (("OPENAI_API_KEY", api_key), ("OPENAI_MODEL", model))
        if not value
    ]
    if missing:
        raise RuntimeError(
            "Missing required LLM configuration variable(s): "
            + ", ".join(missing)
            + f". Set them in the environment or {_ENV_PATH.name} (values never logged)."
        )

    return Config(openai_api_key=api_key, openai_model=model, openai_base_url=base_url,
                  openai_embed_model=embed_model)
