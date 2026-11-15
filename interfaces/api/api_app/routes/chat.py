"""``POST /api/v1/chat`` and ``POST /api/v1/chat/stream`` — one core, two transports (P28, P45).

Non-streaming ``/chat`` is the honest fallback, never a fake progress animation. The stream runs
the turn as a task feeding an ``asyncio.Queue`` and cancels it when the client hangs up.
"""

from __future__ import annotations

import asyncio
import json

from chennai_platform.contracts import ChatProgressEvent, ChatRequest, ChatResponse, Stage
from chennai_platform.contracts.errors import ErrorCode
from chennai_platform.observability import get_logger
from chennai_platform.shared import CORRELATION_HEADER
from chennai_platform.shared.service import correlation_id_of, error_response
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from api_app.chat_service import handle_chat
from api_app.deps import get_state_or_none
from api_app.validation import AgentModelsError, validate_agent_models

logger = get_logger("chennai-api")
router = APIRouter()


# State is resolved inside the handler, not by ``Depends``: a dependency runs even when the body
# fails validation, so a 422 would otherwise build the whole runtime first.
@router.post("/api/v1/chat", response_model=ChatResponse)
async def chat(request: Request, body: ChatRequest):
    cid = correlation_id_of(request)
    logger.info("chat request len=%d", len(body.message), extra={"correlation_id": cid})
    try:
        agent_models = validate_agent_models(body.agent_models)
    except AgentModelsError as exc:
        return error_response(request, ErrorCode.VALIDATION_ERROR, str(exc), 422)
    return await handle_chat(get_state_or_none(request), body, cid, agent_models)


def _sse_frame(event_name: str, data: str) -> str:
    return f"event: {event_name}\ndata: {data}\n\n"


@router.post("/api/v1/chat/stream")
async def chat_stream(request: Request, body: ChatRequest):
    """SSE progress events (P28/P45/P58): classifying → resolving_entities →
    agent_started/agent_finished (one pair per specialist, interleaved) → synthesizing →
    evaluating → final; the final event's data is the complete ChatResponse."""
    cid = correlation_id_of(request)
    logger.info("chat stream request len=%d", len(body.message), extra={"correlation_id": cid})
    try:
        agent_models = validate_agent_models(body.agent_models)
    except AgentModelsError as exc:
        return error_response(request, ErrorCode.VALIDATION_ERROR, str(exc), 422)

    events: asyncio.Queue[tuple[str, str] | None] = asyncio.Queue()

    def _progress(stage: Stage, agent: str | None, status: str | None = None) -> None:
        ev = ChatProgressEvent(stage=stage, agent=agent, status=status, correlation_id=cid)
        # Unbounded queue on this same loop: put_nowait cannot block or raise, so progress
        # stays pure telemetry and can never break the answer.
        events.put_nowait(("progress", ev.model_dump_json()))

    async def _worker() -> None:
        response = await handle_chat(get_state_or_none(request), body, cid, agent_models,
                                     progress=_progress)
        final = ChatProgressEvent(stage=Stage.FINAL, correlation_id=cid).model_dump(mode="json")
        final["response"] = response.model_dump()
        events.put_nowait(("final", json.dumps(final)))
        events.put_nowait(None)

    task = asyncio.create_task(_worker())

    async def _sse():
        try:
            while (item := await events.get()) is not None:
                yield _sse_frame(*item)
        finally:
            # The client hung up (or the stream ended): stop the orchestrator instead of letting
            # it run on unobserved, so a Stop in the UI also stops the specialist fan-out.
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(
        _sse(),
        media_type="text/event-stream",
        headers={CORRELATION_HEADER: cid, "Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
