"""``GET /api/v1/models`` — which models this deployment runs (P59)."""

from __future__ import annotations

from chennai_platform.contracts import ModelsResponse
from chennai_platform.shared.config import allowed_models
from fastapi import APIRouter, Depends

from api_app.deps import AppState, get_state_or_none

router = APIRouter()


@router.get("/api/v1/models", response_model=ModelsResponse)
async def models(state: AppState | None = Depends(get_state_or_none)):  # noqa: B008
    """Which models this deployment is running (P59). No key, no endpoint, no answering-model
    default — only the fixed selectable allowlist and the evaluator's configured model."""
    # Unconfigured is a state, not an error surface for the UI: list the selectable set alone.
    if state is None:
        return ModelsResponse(selectable=sorted(allowed_models()))
    cfg = state.config
    return ModelsResponse(
        selectable=sorted(allowed_models()),
        evaluator_enabled=cfg.evaluator_enabled,
        evaluator_model=cfg.evaluator_model if cfg.evaluator_enabled else None,
    )
