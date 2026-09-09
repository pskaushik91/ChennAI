"""Environment/config loading. Reads process env, falling back to ChennAI/.env.

Secrets are never stored in dumpable module-level globals and never appear in errors —
a failure names the missing variable, never its value.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

# ChennAI/.env lives at the repo root: shared -> chennai_platform -> platform -> ChennAI
_REPO_ROOT = Path(__file__).resolve().parents[3]
_ENV_PATH = _REPO_ROOT / ".env"
#: P61: model NAMES and selection policy, in version control. Secrets and provider endpoints stay
#: in .env — a key is a credential and a base URL is deployment-shaped, but a model name is neither,
#: and root §4 forbids hard-coding one in source. Env vars still override every value here.
_MODELS_PATH = _REPO_ROOT / "config" / "models.toml"


def _load_models_file() -> dict[str, Any]:
    """Read `config/models.toml`. A missing or malformed file is not fatal — the environment can
    supply everything — but it must never fail silently in a way that hides a typo, so the error
    names the file."""
    if not _MODELS_PATH.exists():
        return {}
    try:
        with _MODELS_PATH.open("rb") as fh:
            return tomllib.load(fh)
    except (tomllib.TOMLDecodeError, OSError) as e:
        raise RuntimeError(
            f"Could not read model configuration at {_MODELS_PATH.name}: {type(e).__name__}."
        ) from e


_MODELS = _load_models_file()


# Phase 3 (P29): the fixed set of models the UI may select per agent. Enforced at the
# API boundary (a disallowed model -> VALIDATION_ERROR); the contract stays transport-neutral.
# P61 moved the list out of this file into `config/models.toml` — the names are configuration, not
# source. Any model added there must also be checked against `model_call_kwargs()` in .llm — Luna,
# for one, cannot call tools without a per-model parameter (P50).
ALLOWED_MODELS: frozenset[str] = frozenset(
    _MODELS.get("selectable", {}).get("models", []) or {"gpt-5.4-nano"}
)

#: Provider capability quirks by model name, consumed by `.llm.model_call_kwargs` (P50, moved P61).
MODEL_CALL_KWARGS: dict[str, dict[str, object]] = {
    name: dict(kwargs)
    for name, kwargs in (_MODELS.get("selectable", {}).get("call_kwargs", {}) or {}).items()
}


@dataclass(frozen=True)
class Config:
    """Resolved LLM configuration. ``__repr__`` intentionally omits secret values."""

    openai_api_key: str
    openai_model: str
    openai_base_url: Optional[str] = None
    # Phase 3 (P26): optional embeddings model for RAGi. Absent -> lexical-only retrieval.
    openai_embed_model: Optional[str] = None
    # P58: the independent grounding evaluator runs on a SECOND provider, deliberately not the one
    # answering, so a model cannot audit itself. All three are optional and move together — the
    # feature is simply off unless key + model are both set. The names are provider-neutral
    # (root §4: the provider is a configuration choice, not a hard-coded endpoint).
    #
    # `evaluator_model` is the ONE model name in this config that is not secret: P59 makes it
    # user-visible on purpose, so a reader can see which independent model checked their answer.
    # The key and base URL stay redacted.
    evaluator_api_key: Optional[str] = None
    evaluator_model: Optional[str] = None
    evaluator_base_url: Optional[str] = None
    #: Optional reasoning effort for the evaluator's provider (e.g. "low"). Some endpoints
    #: make reasoning mandatory and slow by default; this is the knob that keeps the check
    #: inside its timeout. Provider-neutral and unset by default, so it is a no-op.
    evaluator_reasoning_effort: Optional[str] = None

    @property
    def evaluator_enabled(self) -> bool:
        return bool(self.evaluator_api_key and self.evaluator_model)

    def __repr__(self) -> str:  # never leak the key or model via repr/logs
        return (f"Config(openai_model=<redacted>, openai_base_url={self.openai_base_url!r}, "
                f"evaluator_enabled={self.evaluator_enabled})")


def load_config() -> Config:
    """Load required LLM config from process env, falling back to ChennAI/.env.

    Raises ``RuntimeError`` naming any missing required variable (never its value).
    Process env always wins over the .env file (``load_dotenv`` does not override).
    """
    if _ENV_PATH.exists():
        load_dotenv(_ENV_PATH, override=False)

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    # Env wins over the file, so a deployment can pin a model without editing the repo (P61).
    model = (os.environ.get("OPENAI_MODEL", "").strip()
             or str(_MODELS.get("defaults", {}).get("model", "")).strip())
    base_url = os.environ.get("OPENAI_BASE_URL", "").strip() or None
    embed_model = os.environ.get("OPENAI_EMBED_MODEL", "").strip() or None
    # EVALUATOR_API_KEY is the provider-neutral name; OPENROUTER_API_KEY is accepted as a
    # fallback so an existing OpenRouter setup works without renaming anything.
    eval_key = (os.environ.get("EVALUATOR_API_KEY", "").strip()
                or os.environ.get("OPENROUTER_API_KEY", "").strip() or None)
    _eval_file = _MODELS.get("evaluator", {})
    eval_model = (os.environ.get("EVALUATOR_MODEL", "").strip()
                  or str(_eval_file.get("model", "")).strip() or None)
    eval_base_url = os.environ.get("EVALUATOR_BASE_URL", "").strip() or None
    eval_effort = (os.environ.get("EVALUATOR_REASONING_EFFORT", "").strip()
                   or str(_eval_file.get("reasoning_effort", "")).strip() or None)

    missing = [
        name
        for name, value in (("OPENAI_API_KEY", api_key), ("OPENAI_MODEL", model))
        if not value
    ]
    if missing:
        raise RuntimeError(
            "Missing required LLM configuration: "
            + ", ".join(missing)
            + f". The API key belongs in {_ENV_PATH.name}; the default model in "
            f"config/{_MODELS_PATH.name} or the OPENAI_MODEL environment variable "
            "(values never logged)."
        )

    return Config(openai_api_key=api_key, openai_model=model, openai_base_url=base_url,
                  openai_embed_model=embed_model, evaluator_api_key=eval_key,
                  evaluator_model=eval_model, evaluator_base_url=eval_base_url,
                  evaluator_reasoning_effort=eval_effort)
