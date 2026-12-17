"""One chat turn: remember the user's turn → run the agents → remember the reply (T6.1; P16).

Shared by the JSON and SSE endpoints. Memory is enhancement, not correctness: a memory failure is
logged by exception type and never blocks or ungrounds the answer. Any other failure becomes the
sanitized ``INTERNAL_ERROR`` answer — never a stack trace, raw payload or secret.
"""

from __future__ import annotations

from collections.abc import Mapping

from chennai_platform.contracts import ChatRequest, ChatResponse, ConversationCost
from chennai_platform.observability import get_logger
from chennai_platform.shared.usage import ModelTally, metering

from agents.public import ProgressCallback, TurnRequest, link_entities
from api_app.agent_config import effective_overrides, evaluator_disabled, load_snapshot, stamp
from api_app.deps import AppState
from api_app.memory_facts import extract_facts
from api_app.response import conversation_cost, internal_error, result_to_chat

logger = get_logger("chennai-api")


async def _remember_user_turn(state: AppState, conversation_id: str, message: str,
                              correlation_id: str) -> str | None:
    """Record the user turn (linked entities + light facts); return the compact memory context."""
    if state.memory is None:
        return None
    try:
        entities = link_entities(state.runtime, message)
        facts = await extract_facts(state.runtime.llm, state.runtime.model, message)
        state.memory.add_turn(conversation_id, "user", message, entities, facts)
        return state.memory.context(conversation_id) or None
    except Exception as e:  # memory is enhancement, not correctness
        logger.info("memory skipped: %s", type(e).__name__, extra={"correlation_id": correlation_id})
        return None


def _remember_reply(state: AppState, conversation_id: str, reply: str) -> None:
    if state.memory is None:
        return
    try:
        state.memory.add_turn(conversation_id, "assistant", reply)
    except Exception:  # noqa: BLE001, S110 — the answer is already built; memory never blocks it
        pass


def _settle_cost(state: AppState, conversation_id: str | None,
                 tallies: Mapping[str, ModelTally], correlation_id: str) -> ConversationCost | None:
    """Add this turn's cost to the conversation's running total and return that total (P86).

    Runs in ``handle_chat``'s ``finally``, so a turn the user stopped is still recorded. Without a
    ``conversation_id`` the turn is the whole conversation. Without memory, or when it fails, there
    is no honest total to show, so None — never a smaller figure that looks like the total.
    """
    if not conversation_id:
        return conversation_cost(tallies)
    if state.memory is None:
        return None
    try:
        if tallies:
            state.memory.add_costs(conversation_id, tallies)
        return conversation_cost(state.memory.costs(conversation_id))
    except Exception as e:  # accounting is enhancement, never blocks the answer
        logger.info("cost not recorded: %s", type(e).__name__,
                    extra={"correlation_id": correlation_id})
        return None


async def handle_chat(state: AppState | None, body: ChatRequest, correlation_id: str,
                      agent_models: Mapping[str, str],
                      progress: ProgressCallback | None = None) -> ChatResponse:
    """The whole turn, metered: every LLM call inside it is costed (P86). ``state`` is None when
    the API is unconfigured."""
    if state is None:
        return internal_error(correlation_id)
    with metering() as meter:
        try:
            response = await _answer(state, body, correlation_id, agent_models, progress)
        finally:  # also on cancellation: a stopped turn's calls were billed too
            cost = _settle_cost(state, body.conversation_id, meter.tallies(), correlation_id)
    return response.model_copy(update={"conversation_cost": cost})


async def _answer(state: AppState, body: ChatRequest, correlation_id: str,
                  agent_models: Mapping[str, str],
                  progress: ProgressCallback | None) -> ChatResponse:
    """Remember the user's turn, run the agents, remember the reply."""
    try:
        conversation_id = body.conversation_id or correlation_id
        history = [{"role": t.role, "content": t.content} for t in (body.history or [])]
        memory_context = await _remember_user_turn(state, conversation_id, body.message,
                                                   correlation_id)
        # Loaded once, at the start: a save during this turn applies from the next one (P81).
        snapshot = load_snapshot(state, correlation_id)
        overrides = effective_overrides(snapshot)
        logger.info("agent config revision=%d edited=%s", snapshot.revision,
                    ",".join(sorted(overrides)) or "-", extra={"correlation_id": correlation_id})
        result = await state.runtime.run_turn(
            TurnRequest.build(body.message, history, memory_context, dict(agent_models), overrides),
            correlation_id, progress=progress, evaluate=not evaluator_disabled(overrides))
        response = result_to_chat(result, agent_config=stamp(snapshot, overrides, result))
        _remember_reply(state, conversation_id, response.message_markdown)
        return response
    except Exception as e:  # sanitized — never leak internals/secrets
        logger.info("chat internal error: %s", type(e).__name__,
                    extra={"correlation_id": correlation_id})
        return internal_error(correlation_id)
