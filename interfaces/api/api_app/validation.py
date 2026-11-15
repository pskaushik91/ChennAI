"""The ``agent_models`` allowlist, enforced at the API boundary (T6.1; P29, P50, P61).

Kept here rather than in the chat contract so the contract stays transport-neutral: any agent name
outside the selectable roster, or any model outside ``[selectable].models``, is a VALIDATION_ERROR.
"""

from __future__ import annotations

from collections.abc import Mapping

from chennai_platform.shared.config import allowed_models

from agents.public import MODEL_SELECTABLE_AGENTS


class AgentModelsError(ValueError):
    """An ``agent_models`` entry names an unknown agent or a model outside the allowlist."""


def validate_agent_models(agent_models: Mapping[str, str] | None) -> dict[str, str]:
    """P29: reject any model outside the fixed allowlist (and unknown agent names)."""
    if not agent_models:
        return {}
    for agent, model in agent_models.items():
        if agent not in MODEL_SELECTABLE_AGENTS:
            raise AgentModelsError(f"Unknown agent '{agent}' in agent_models.")
        if model not in allowed_models():
            raise AgentModelsError(
                f"Model '{model}' for agent '{agent}' is not in the allowed set "
                f"{sorted(allowed_models())}."
            )
    return dict(agent_models)
