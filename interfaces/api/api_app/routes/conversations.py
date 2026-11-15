"""``DELETE /api/v1/conversations/{conversation_id}`` — purge one conversation's memory (P49)."""

from __future__ import annotations

from chennai_platform.contracts import ConversationDeleteResponse
from chennai_platform.contracts.errors import ErrorCode
from chennai_platform.observability import get_logger
from chennai_platform.shared.service import correlation_id_of, error_response
from fastapi import APIRouter, Depends, Request

from api_app.deps import AppState, get_state

logger = get_logger("chennai-api")
router = APIRouter()

_MAX_ID_CHARS = 200


@router.delete("/api/v1/conversations/{conversation_id}",
               response_model=ConversationDeleteResponse)
async def delete_conversation(request: Request, conversation_id: str,
                              state: AppState = Depends(get_state)):  # noqa: B008 — FastAPI idiom
    """Purge one conversation's memory graph when the user deletes it in the UI (P49).

    Idempotent and deliberately forgiving. The UI has already removed the conversation from
    its own list before calling this, so there is nothing it could do with a failure: an
    unknown id is a success with ``nodes_removed=0``, and a store failure is reported as
    ``deleted=false`` at 200 rather than a 5xx. That follows memory/CLAUDE.md's rule that a
    memory failure must never block the user — here the user's actual goal (the conversation
    is gone from their sidebar) has already succeeded.

    Only a malformed id is a real error.
    """
    cid = correlation_id_of(request)
    if not conversation_id.strip() or len(conversation_id) > _MAX_ID_CHARS:
        return error_response(request, ErrorCode.VALIDATION_ERROR, "Malformed conversation_id.", 422)

    def result(deleted: bool, removed: int) -> ConversationDeleteResponse:
        return ConversationDeleteResponse(conversation_id=conversation_id, deleted=deleted,
                                          nodes_removed=removed, correlation_id=cid)

    if state.memory is None:
        # Memory is optional; nothing was ever stored, so the delete is vacuously satisfied.
        return result(True, 0)
    try:
        # Called inline, matching add_turn/context on the chat path: the libSQL client is
        # synchronous and shared, and threading one call site alone would introduce a new
        # concurrency shape against it. Moving ALL memory calls off the loop is the real fix
        # and is recorded in the Phase 5+ backlog.
        removed = state.memory.delete_conversation(conversation_id)
    except Exception as e:  # noqa: BLE001
        # Only the exception TYPE is logged and nothing is echoed to the client.
        logger.info("conversation delete failed: %s", type(e).__name__,
                    extra={"correlation_id": cid})
        return result(False, 0)
    logger.info("conversation deleted nodes=%d", removed, extra={"correlation_id": cid})
    return result(True, removed)
