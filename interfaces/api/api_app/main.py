"""Public ChennAI query API. Thin transport/validation layer over the orchestrator.

Routes every chat turn to the orchestrator (``agents/orchestrator``), which owns routing,
entity resolution, specialist fan-out, and synthesis. (Phase 1 routed directly to the
NSE/Stress agent; the orchestrator replaced that route in Phase 2 behind the *same* chat
contract.) Two endpoints share one core: ``POST /api/v1/chat`` (JSON) and
``POST /api/v1/chat/stream`` (SSE progress events, P28).

This layer owns transport concerns only — request validation, the ``agent_models`` allowlist
check (P29), correlation IDs, per-conversation memory orchestration (P16), claim-derived
response assembly, and sanitized error mapping. No agent logic, no direct tool/LLM calls
beyond invoking the orchestrator and the light memory fact pass, no secrets in responses/logs.
"""

from __future__ import annotations

import re
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Repo root on sys.path so `agents` and `data` are importable (installed: chennai_platform).
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import asyncio  # noqa: E402
import json  # noqa: E402
from typing import Optional  # noqa: E402

from chennai_platform.contracts import (  # noqa: E402
    ChatProgressEvent,
    ChatRequest,
    ChatResponse,
    ConversationDeleteResponse,
    DataQuality,
    ErrorState,
    HealthResponse,
    ModelsResponse,
    ProvenanceItem,
    ReadyResponse,
)
from chennai_platform.contracts.agent_result import AgentResult, AgentStatus  # noqa: E402
from chennai_platform.observability import get_logger  # noqa: E402
from chennai_platform.shared import CORRELATION_HEADER, new_correlation_id  # noqa: E402
from chennai_platform.shared.config import ALLOWED_MODELS, load_config  # noqa: E402
from chennai_platform.shared.llm import (  # noqa: E402
    get_async_llm_client,
    get_evaluator_client,
    model_call_kwargs,
)
from fastapi import FastAPI, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse, StreamingResponse  # noqa: E402

from agents._runtime import RegistryResolver, make_gateway_client  # noqa: E402
from agents._runtime.retrieval_client import RetrievalClient  # noqa: E402
from agents.evaluator import build_roster  # noqa: E402
from agents.load import load_agent_module, preload_all  # noqa: E402
from agents.orchestrator.orchestrator import run_orchestrator  # noqa: E402
from memory import ConversationMemory  # noqa: E402

logger = get_logger("chennai-api")

# Loaded lazily/once at startup so import never triggers a live LLM handshake.
_STATE: dict = {}


def _ensure_ready() -> dict:
    if "resolver" not in _STATE:
        _STATE["resolver"] = RegistryResolver()
        _STATE["gateway"] = make_gateway_client()
        _STATE["retrieval"] = RetrievalClient()
        _STATE["memory"] = ConversationMemory()
    if "config" not in _STATE:
        cfg = load_config()
        _STATE["config"] = cfg
        _STATE["model"] = cfg.openai_model
        _STATE["llm"] = get_async_llm_client(cfg)
        # P58: the independent grounding evaluator, on its own provider. None when unconfigured,
        # which simply leaves `evaluation` null on every response.
        _STATE["evaluator_llm"] = get_evaluator_client(cfg)
        _STATE["evaluator_model"] = cfg.evaluator_model
        _STATE["evaluator_reasoning_effort"] = cfg.evaluator_reasoning_effort
    return _STATE


def _evaluator_roster(state: dict) -> Optional[dict]:
    """The evaluator's compact agent roster, built once and cached (never per turn)."""
    if "evaluator_roster" not in state:
        state["evaluator_roster"] = build_roster() if state.get("evaluator_llm") else None
    return state["evaluator_roster"]


_FACT_SYSTEM = (
    "Extract only DURABLE facts the user explicitly states about THEMSELVES from their message "
    "(not about counterparties or data). Return strict JSON: "
    '{"user_name": string|null, "interests": string[], "note": string|null}. '
    "interests = topics/metrics they say they care about. If nothing is stated, use null/[]."
)


# First-person cues that indicate the user is stating something about themselves. Fact extraction
# (an LLM call) runs ONLY when a cue is present, so ordinary data queries add no latency.
_PERSONAL_CUE = re.compile(
    r"\b(my name|i am|i'm|im |call me|i prefer|i like|i care about|i'm interested|i work|"
    r"i want to focus|address me)\b",
    re.IGNORECASE,
)


async def _extract_facts(llm, model: str, message: str) -> list[dict]:
    """Light LLM fact extraction (hybrid KG). Best-effort; never blocks the answer on failure."""
    if not _PERSONAL_CUE.search(message):
        return []  # no personal cue -> skip the extraction call entirely
    try:
        resp = await llm.chat.completions.create(
            model=model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _FACT_SYSTEM},
                {"role": "user", "content": message[:1000]},
            ],
            # NB: this call uses the configured default model and deliberately ignores
            # agent_models -- fact extraction is not an agent (P50).
            **model_call_kwargs(model),
        )
        data = json.loads(resp.choices[0].message.content or "{}")
    except Exception:
        return []
    facts: list[dict] = []
    if isinstance(data.get("user_name"), str) and data["user_name"].strip():
        facts.append({"key": "user_name", "value": data["user_name"].strip()})
    for interest in data.get("interests") or []:
        if isinstance(interest, str) and interest.strip():
            facts.append({"key": f"interest:{interest.strip().lower()}", "value": interest.strip()})
    if isinstance(data.get("note"), str) and data["note"].strip():
        facts.append({"key": f"note:{data['note'].strip()[:40]}", "value": data["note"].strip()})
    return facts


def _linked_entities(resolver: RegistryResolver, message: str) -> list[dict]:
    """Deterministic entity-linking against the canonical registry (grounded, no LLM)."""
    out: list[dict] = []
    for res in resolver.scan_message(message):
        if res.status == "resolved" and res.counterparty_id:
            out.append(
                {"counterparty_id": res.counterparty_id, "display_name": resolver.display_name(res.counterparty_id)}
            )
    return out


def _severity_from_claims(result: AgentResult) -> str | None:
    """Highest risk flag across grounded utilization figures (thresholds match the agent).

    Computed from claim VALUES (never from free-text warnings), so a summary line that merely
    mentions the word 'BREACH' can't produce a false breach signal.

    On a trend turn the claims span several reporting dates (P41); severity describes the
    CURRENT state, so only the most recent date's figures count. Otherwise a limit that
    breached in April would keep flying a red badge months after it was remediated.
    """
    pct_claims = [c for c in result.claims if c.unit == "%" and c.value is not None]
    if not pct_claims:
        return None
    latest = max(c.as_of_date for c in pct_claims)
    pct_values = [c.value for c in pct_claims if c.as_of_date == latest]
    if any(v > 100.0 for v in pct_values):
        return "BREACH"
    if any(v > 85.0 for v in pct_values):
        return "WARNING"
    return "OK"


def _worst_quality(qualities: list[DataQuality]) -> DataQuality | None:
    if not qualities:
        return None
    order = {DataQuality.STALE: 0, DataQuality.PARTIAL: 1, DataQuality.COMPLETE: 2}
    return min(qualities, key=lambda q: order[q])


def _result_to_chat(result: AgentResult) -> ChatResponse:
    provenance = [
        ProvenanceItem(
            text=c.text, source_system=c.source_system, tool=c.tool,
            as_of_date=c.as_of_date, data_quality=c.data_quality,
        )
        for c in result.claims
    ]
    source_systems = sorted({c.source_system for c in result.claims})
    # Unchanged and deliberately claim-derived: `tools_used` means "tools that grounded a claim".
    # The complete ledger — including calls that grounded nothing, and calls that failed — travels
    # separately as `tool_calls` (P58), so neither field has to lie to serve the other.
    tools_used = sorted({c.tool for c in result.claims})
    as_of = result.claims[0].as_of_date if result.claims else None
    qualities = [c.data_quality for c in result.claims]
    if result.status == AgentStatus.PARTIAL:
        # A specialist timed out or failed (P45): some domains are genuinely missing, so the
        # response's data quality must say PARTIAL even though every claim we DID get is complete.
        # _worst_quality keeps STALE winning over PARTIAL.
        qualities = qualities + [DataQuality.PARTIAL]
    data_quality = _worst_quality(qualities)

    # PARTIAL keeps the grounded narrative — the missing domains are carried by `limitations`,
    # which the UI renders with a LIMITED badge. Only a turn with nothing grounded falls through
    # to the limitation-only branch.
    if result.status in (AgentStatus.OK, AgentStatus.PARTIAL):
        message = result.narrative or _facts_markdown(result)
        error_state = None
    else:
        # Honest but friendly limitation — never a fake factual answer, never a blunt "no".
        lim = " ".join(result.limitations) or (
            "I couldn't ground that with live data just now. I can help with NSE utilization vs. "
            "limits for a counterparty, product-level exposure, or the list of counterparties I "
            "have data on."
        )
        message = lim
        error_state = ErrorState(
            code="NO_GROUNDED_DATA" if result.status != AgentStatus.REFUSED else "OUT_OF_SCOPE",
            message=lim,
        )

    return ChatResponse(
        message_markdown=message,
        provenance=provenance,
        source_systems=source_systems,
        tools_used=tools_used,
        as_of_date=as_of,
        data_quality=data_quality,
        correlation_id=result.correlation_id,
        severity=_severity_from_claims(result),
        warnings=result.warnings,
        limitations=result.limitations,
        error_state=error_state,
        # P58 — the grounding audit, passed through faithfully. This layer never synthesizes a
        # ledger entry or a verdict; it only transports what the runtime recorded.
        tool_calls=result.tool_calls,
        agents_consulted=result.agents_consulted,
        evaluation=result.evaluation,
    )


def _facts_markdown(result: AgentResult) -> str:
    return "\n".join(f"- {c.text}" for c in result.claims)


# Agents whose model may be overridden per request (orchestrator + the six specialists, P29).
_MODEL_AGENTS = {"orchestrator", "nse-stress", "limmon", "jira", "capital-rwa", "gsst-hvar", "release-notes"}


class _AgentModelsError(ValueError):
    pass


def _validate_agent_models(agent_models: dict[str, str] | None) -> dict[str, str]:
    """P29: reject any model outside the fixed allowlist (and unknown agent names)."""
    if not agent_models:
        return {}
    for agent, model in agent_models.items():
        if agent not in _MODEL_AGENTS:
            raise _AgentModelsError(f"Unknown agent '{agent}' in agent_models.")
        if model not in ALLOWED_MODELS:
            raise _AgentModelsError(
                f"Model '{model}' for agent '{agent}' is not in the allowed set "
                f"{sorted(ALLOWED_MODELS)}."
            )
    return dict(agent_models)


def _error_response(code: str, message: str, cid: str, status_code: int = 422) -> JSONResponse:
    """The canonical error envelope. Used wherever FastAPI's own validation cannot fire.

    A `str` path parameter never trips RequestValidationError, so the conversation-delete route has
    to produce this shape itself or it would silently break the platform-wide error contract.
    """
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message,
                           "correlation_id": cid, "details": None}},
        headers={CORRELATION_HEADER: cid},
    )


def _agent_models_error_response(exc: _AgentModelsError, cid: str) -> JSONResponse:
    return _error_response("VALIDATION_ERROR", str(exc), cid)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Warm the shared clients up front and shut the MCP sessions down cleanly.

    The stdio gateway client holds one long-lived server subprocess per agent (P47), so it needs
    a real shutdown hook — without one those children outlive the API. Startup work is
    best-effort: a cold dependency must never stop the API from coming up (same rule as
    ``preload_all``), it just falls back to the lazy ``_ensure_ready`` path on first request.
    """
    try:
        _ensure_ready()
        preload_all()
    except Exception:  # noqa: BLE001 — warmup is an optimisation, never a startup gate
        logger.info("startup warmup skipped", exc_info=False)
    try:
        yield
    finally:
        gateway = _STATE.get("gateway")
        if gateway is not None and hasattr(gateway, "aclose"):
            try:
                await gateway.aclose()
            except Exception:  # noqa: BLE001 — shutdown must not raise out of the lifespan
                logger.info("gateway shutdown incomplete", exc_info=False)
        # memory/CLAUDE.md has always said the API "closes it on shutdown"; until P49 it did not,
        # so the sync libSQL client's background thread leaked on every shutdown.
        memory = _STATE.get("memory")
        if memory is not None:
            try:
                memory.close()
            except Exception:  # noqa: BLE001 — same rule: shutdown never raises
                logger.info("memory shutdown incomplete", exc_info=False)


def create_app() -> FastAPI:
    app = FastAPI(title="ChennAI Query API", version="0.1.0", lifespan=_lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173", "http://127.0.0.1:5173",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def correlation_mw(request: Request, call_next):
        cid = request.headers.get(CORRELATION_HEADER) or new_correlation_id()
        request.state.correlation_id = cid
        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = cid
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        cid = getattr(request.state, "correlation_id", new_correlation_id())
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "Invalid chat request.",
                                "correlation_id": cid, "details": None}},
            headers={CORRELATION_HEADER: cid},
        )

    @app.get("/health", response_model=HealthResponse)
    async def health():
        return HealthResponse(status="ok", service="chennai-api")

    @app.get("/api/v1/models", response_model=ModelsResponse)
    async def models():
        """Which models this deployment is running (P59). No key, no endpoint, no answering-model
        default — only the fixed selectable allowlist and the evaluator's configured model."""
        cfg = _STATE.get("config")
        if cfg is None:
            try:
                cfg = _ensure_ready()["config"]
            except Exception as e:  # unconfigured is a state, not an error surface for the UI
                logger.info("models: config unavailable: %s", type(e).__name__)
                return ModelsResponse(selectable=sorted(ALLOWED_MODELS))
        return ModelsResponse(
            selectable=sorted(ALLOWED_MODELS),
            evaluator_enabled=cfg.evaluator_enabled,
            evaluator_model=cfg.evaluator_model if cfg.evaluator_enabled else None,
        )

    @app.get("/ready", response_model=ReadyResponse)
    async def ready():
        checks = {"agent_loaded": False, "config": False, "gateway": False}
        try:
            load_agent_module("nse-stress")
            checks["agent_loaded"] = True
        except Exception:
            pass
        try:
            load_config()
            checks["config"] = True
        except Exception:
            pass
        try:
            await make_gateway_client().list_tools("nse-stress")
            checks["gateway"] = True
        except Exception:
            pass
        ok = all(checks.values())
        return JSONResponse(
            status_code=200 if ok else 503,
            content=ReadyResponse(ready=ok, service="chennai-api", checks=checks).model_dump(),
        )

    async def _handle_chat(body: ChatRequest, cid: str, agent_models: dict[str, str],
                           progress=None) -> ChatResponse:
        """Shared chat core for the JSON and SSE endpoints. Sanitized on failure."""
        try:
            state = _ensure_ready()
            history = [{"role": t.role, "content": t.content} for t in (body.history or [])]

            # Per-conversation memory (libSQL KG): record the user turn (entities + light facts),
            # then retrieve a compact context for the agent. Memory never blocks the answer.
            conversation_id = body.conversation_id or cid
            memory = state.get("memory")
            memory_context = None
            if memory is not None:
                try:
                    entities = _linked_entities(state["resolver"], body.message)
                    facts = await _extract_facts(state["llm"], state["model"], body.message)
                    memory.add_turn(conversation_id, "user", body.message, entities, facts)
                    memory_context = memory.context(conversation_id) or None
                except Exception as me:  # memory is enhancement, not correctness
                    logger.info("memory skipped: %s", type(me).__name__, extra={"correlation_id": cid})

            result = await run_orchestrator(
                question=body.message,
                history=history,
                llm=state["llm"],
                model=state["model"],
                correlation_id=cid,
                gateway=state.get("gateway"),
                resolver=state.get("resolver"),
                retrieval=state.get("retrieval"),
                memory_context=memory_context,
                agent_models=agent_models,
                progress=progress,
                evaluator_llm=state.get("evaluator_llm"),
                evaluator_model=state.get("evaluator_model"),
                evaluator_roster=_evaluator_roster(state),
                evaluator_reasoning_effort=state.get("evaluator_reasoning_effort"),
            )
            response = _result_to_chat(result)
            if memory is not None:
                try:
                    memory.add_turn(conversation_id, "assistant", response.message_markdown)
                except Exception:
                    pass
            return response
        except Exception as e:  # sanitized — never leak internals/secrets
            logger.info("chat internal error: %s", type(e).__name__, extra={"correlation_id": cid})
            return ChatResponse(
                message_markdown=(
                    "⚠️ The service hit an internal error handling this request. "
                    "No grounded answer was produced."
                ),
                correlation_id=cid,
                error_state=ErrorState(code="INTERNAL_ERROR", message="Internal error; see server logs."),
            )

    @app.post("/api/v1/chat", response_model=ChatResponse)
    async def chat(request: Request, body: ChatRequest):
        cid = getattr(request.state, "correlation_id", new_correlation_id())
        logger.info("chat request len=%d", len(body.message), extra={"correlation_id": cid})
        try:
            agent_models = _validate_agent_models(body.agent_models)
        except _AgentModelsError as exc:
            return _agent_models_error_response(exc, cid)
        return await _handle_chat(body, cid, agent_models)

    @app.post("/api/v1/chat/stream")
    async def chat_stream(request: Request, body: ChatRequest):
        """SSE progress events (P28/P45/P58): classifying → resolving_entities →
        agent_started/agent_finished (one pair per specialist, interleaved) → synthesizing →
        evaluating → final; the final event's data is the complete ChatResponse."""
        cid = getattr(request.state, "correlation_id", new_correlation_id())
        logger.info("chat stream request len=%d", len(body.message), extra={"correlation_id": cid})
        try:
            agent_models = _validate_agent_models(body.agent_models)
        except _AgentModelsError as exc:
            return _agent_models_error_response(exc, cid)

        events: "asyncio.Queue[tuple[str, str] | None]" = asyncio.Queue()

        def _progress(stage: str, agent: str | None, status: str | None = None) -> None:
            ev = ChatProgressEvent(stage=stage, agent=agent, status=status, correlation_id=cid)
            # Unbounded queue on this same loop: put_nowait cannot block or raise, so progress
            # stays pure telemetry and can never break the answer.
            events.put_nowait(("progress", ev.model_dump_json()))

        async def _worker() -> None:
            response = await _handle_chat(body, cid, agent_models, progress=_progress)
            final = ChatProgressEvent(stage="final", correlation_id=cid).model_dump()
            final["response"] = response.model_dump()
            events.put_nowait(("final", json.dumps(final)))
            events.put_nowait(None)

        task = asyncio.create_task(_worker())

        async def _sse():
            try:
                while True:
                    item = await events.get()
                    if item is None:
                        break
                    event_name, data = item
                    yield f"event: {event_name}\ndata: {data}\n\n"
            finally:
                # The client hung up (or the stream ended): stop the orchestrator instead of
                # letting it run on unobserved. The previous daemon thread could not be cancelled,
                # so a Stop in the UI left the whole specialist fan-out running server-side.
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        return StreamingResponse(
            _sse(),
            media_type="text/event-stream",
            headers={CORRELATION_HEADER: cid, "Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.delete("/api/v1/conversations/{conversation_id}",
                response_model=ConversationDeleteResponse)
    async def delete_conversation(request: Request, conversation_id: str):
        """Purge one conversation's memory graph when the user deletes it in the UI (P49).

        Idempotent and deliberately forgiving. The UI has already removed the conversation from
        its own list before calling this, so there is nothing it could do with a failure: an
        unknown id is a success with ``nodes_removed=0``, and a store failure is reported as
        ``deleted=false`` at 200 rather than a 5xx. That follows memory/CLAUDE.md's rule that a
        memory failure must never block the user — here the user's actual goal (the conversation
        is gone from their sidebar) has already succeeded.

        Only a malformed id is a real error.
        """
        cid = getattr(request.state, "correlation_id", new_correlation_id())
        if not conversation_id.strip() or len(conversation_id) > 200:
            return _error_response("VALIDATION_ERROR", "Malformed conversation_id.", cid)

        memory = _ensure_ready().get("memory")
        if memory is None:
            # Memory is optional; nothing was ever stored, so the delete is vacuously satisfied.
            return ConversationDeleteResponse(
                conversation_id=conversation_id, deleted=True, nodes_removed=0, correlation_id=cid)

        try:
            # Called inline, matching add_turn/context on the chat path: the libSQL client is
            # synchronous and shared, and threading one call site alone would introduce a new
            # concurrency shape against it. Moving ALL memory calls off the loop is the real fix
            # and is recorded in the root CLAUDE.md Phase 5+ backlog.
            removed = memory.delete_conversation(conversation_id)
        except Exception as e:  # noqa: BLE001
            # Only the exception TYPE is logged and nothing is echoed to the client.
            logger.info("conversation delete failed: %s", type(e).__name__,
                        extra={"correlation_id": cid})
            return ConversationDeleteResponse(
                conversation_id=conversation_id, deleted=False, nodes_removed=0, correlation_id=cid)

        logger.info("conversation deleted nodes=%d", removed, extra={"correlation_id": cid})
        return ConversationDeleteResponse(
            conversation_id=conversation_id, deleted=True, nodes_removed=removed,
            correlation_id=cid)

    return app


app = create_app()
