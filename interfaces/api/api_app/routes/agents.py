"""``GET /api/v1/agents`` — the agent hierarchy for the Agent Canvas (read-only in Phase 1).

Each node's model, prompt sections, locked rules and tools come from ``agents.public``; this route
adds only the deployment facts. Model names and prompt text are shown by design; no key, base URL,
tool result or stack trace ever is.
"""

from __future__ import annotations

from chennai_platform.contracts import AgentCanvasResponse
from chennai_platform.contracts.errors import ErrorCode
from chennai_platform.observability import get_logger
from chennai_platform.shared.config import allowed_models
from chennai_platform.shared.service import correlation_id_of, error_response
from fastapi import APIRouter, Depends, Request

from agents.public import describe_agents
from api_app.deps import AppState, get_state_or_none

logger = get_logger("chennai-api")
router = APIRouter()


@router.get("/api/v1/agents", response_model=AgentCanvasResponse)
async def agents(request: Request, state: AppState | None = Depends(get_state_or_none)):  # noqa: B008
    """Every agent with its code defaults. Saved editing arrives in Phase 2, so for now nothing
    is saved (``revision=0``) and nothing is writable."""
    cid = correlation_id_of(request)
    if state is None:
        return error_response(request, ErrorCode.UPSTREAM_UNAVAILABLE,
                              "The agent configuration is unavailable.", 503)
    try:
        nodes = await describe_agents(state.runtime)
    except Exception as e:  # noqa: BLE001 — never a raw 500 or a trace; the type only (P45)
        logger.error("agent canvas failed: %s", type(e).__name__, extra={"correlation_id": cid})
        return error_response(request, ErrorCode.INTERNAL_ERROR,
                              "The agent configuration could not be built.", 500)
    logger.info("agent canvas served nodes=%d", len(nodes), extra={"correlation_id": cid})
    return AgentCanvasResponse(revision=0, writable=False, store_available=True,
                               selectable_models=sorted(allowed_models()), nodes=nodes,
                               correlation_id=cid)
