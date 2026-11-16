"""The Agent Canvas routes: read the agents (P80), and save or reset their edits (P81).

``GET /api/v1/agents`` serves every agent's code defaults plus its saved edits. ``PUT`` replaces
one agent's whole override; ``DELETE`` resets one agent or all of them. Every write names the
revision it was based on (409 ``CONFLICT`` when someone saved first), is refused with 403
``READ_ONLY`` when the deployment switched writes off, and returns the fresh canvas. A write that
would change nothing appends no revision. Model names and
prompt text are shown by design; no key, base URL, tool result, stack trace — or, in an error,
any submitted text — ever is.

The history routes (P82) list the revisions and serve any one of them. A revert saves an old
revision's configuration as a new revision, after fitting it to today's agents.
"""

from __future__ import annotations

from chennai_platform.contracts import (
    AgentCanvasResponse,
    AgentConfigDocument,
    AgentConfigHistoryResponse,
    AgentConfigRevertRequest,
    AgentConfigRevisionResponse,
    AgentConfigUpdate,
    AgentNode,
    AgentOverride,
    RevisionInfo,
)
from chennai_platform.contracts.errors import ErrorCode
from chennai_platform.observability import get_logger
from chennai_platform.shared.config import allowed_models
from chennai_platform.shared.service import correlation_id_of, error_response
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from agentconfig import StaleRevision
from agents.public import describe_agents
from api_app.agent_config import (
    AgentConfigError,
    Snapshot,
    changed_agents,
    is_empty,
    load_snapshot,
    reconcile,
    validate_override,
)
from api_app.deps import AppState, get_state_or_none

logger = get_logger("chennai-api")
router = APIRouter()


class _Refused(Exception):
    """A write refused with an error envelope (status, code, message)."""

    def __init__(self, status: int, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


async def _nodes(state: AppState) -> list[AgentNode]:
    try:
        return await describe_agents(state.runtime)
    except Exception as e:  # noqa: BLE001 — never a raw 500 or a trace; the type only (P45)
        logger.error("agent canvas failed: %s", type(e).__name__)
        raise _Refused(500, ErrorCode.INTERNAL_ERROR,
                       "The agent configuration could not be built.") from None


def _canvas(state: AppState, snapshot: Snapshot, nodes: list[AgentNode], cid: str) -> AgentCanvasResponse:
    for node in nodes:
        override = snapshot.document.agents.get(node.name)
        node.override = None if is_empty(override) else override
        node.modified = node.override is not None
    return AgentCanvasResponse(revision=snapshot.revision, writable=state.settings.agent_config_writable,
                               store_available=snapshot.available,
                               selectable_models=sorted(allowed_models()), nodes=nodes,
                               correlation_id=cid)


def _write(state: AppState, document: AgentConfigDocument, expected: int, action: str,
           changed: list[str], cid: str) -> None:
    """Append one revision, mapping the store's failures to refusals."""
    if not state.settings.agent_config_writable:
        raise _Refused(403, ErrorCode.READ_ONLY, "Editing is switched off for this deployment.")
    if state.agent_config is None:
        raise _Refused(503, ErrorCode.UPSTREAM_UNAVAILABLE, "Saved configuration is unavailable.")
    try:
        revision = state.agent_config.save(document, expected, action, changed)
    except StaleRevision:
        raise _Refused(409, ErrorCode.CONFLICT,
                       "Someone else saved first. Review and save again.") from None
    except Exception as e:  # noqa: BLE001
        logger.info("agent config save failed: %s", type(e).__name__, extra={"correlation_id": cid})
        raise _Refused(503, ErrorCode.UPSTREAM_UNAVAILABLE, "Saved configuration is unavailable.") from None
    logger.info("agent config %s revision=%d agents=%s", action, revision, ",".join(changed),
                extra={"correlation_id": cid})


def _changes_nothing(state: AppState, snapshot: Snapshot, document: AgentConfigDocument,
                     expected: int) -> bool:
    """True when the write would store what is already current, so no revision is appended: the
    history keeps its 50 rows for real changes (``python -m agentconfig reset`` skips the same
    way). Refusals still come first — with writes switched off, no store, or a stale
    ``expected``, this is False and ``_write`` refuses as usual."""
    return (state.settings.agent_config_writable and snapshot.available
            and expected == snapshot.revision and document == snapshot.document)


def _current(state: AppState, cid: str) -> Snapshot:
    snapshot = load_snapshot(state, cid)
    if not snapshot.available and state.agent_config is not None:
        raise _Refused(503, ErrorCode.UPSTREAM_UNAVAILABLE, "Saved configuration is unavailable.")
    return snapshot


def _refusal(request: Request, e: _Refused) -> JSONResponse:
    return error_response(request, e.code, e.message, e.status)


def _unconfigured(request: Request) -> JSONResponse:
    return error_response(request, ErrorCode.UPSTREAM_UNAVAILABLE,
                          "The agent configuration is unavailable.", 503)


@router.get("/api/v1/agents", response_model=AgentCanvasResponse)
async def agents(request: Request, state: AppState | None = Depends(get_state_or_none)):  # noqa: B008
    """Every agent with its code defaults and saved edits."""
    if state is None:
        return _unconfigured(request)
    cid = correlation_id_of(request)
    try:
        nodes = await _nodes(state)
    except _Refused as e:
        return _refusal(request, e)
    return _canvas(state, load_snapshot(state, cid), nodes, cid)


def _read_store(state: AppState, cid: str, read):
    """Run one read against the store, mapping a missing or failing store to a 503."""
    if state.agent_config is None:
        raise _Refused(503, ErrorCode.UPSTREAM_UNAVAILABLE, "Saved configuration is unavailable.")
    try:
        return read(state.agent_config)
    except Exception as e:  # noqa: BLE001 — the type only (P45)
        logger.info("agent config read failed: %s", type(e).__name__, extra={"correlation_id": cid})
        raise _Refused(503, ErrorCode.UPSTREAM_UNAVAILABLE, "Saved configuration is unavailable.") from None


def _revision(state: AppState, revision: int, cid: str) -> tuple[RevisionInfo, AgentConfigDocument]:
    found = _read_store(state, cid, lambda store: store.get(revision))
    if found is None:
        raise _Refused(404, ErrorCode.NOT_FOUND, f"Revision {revision} does not exist.")
    return found


# The static history and revert paths are registered before ``/{agent}``.
@router.get("/api/v1/agents/history", response_model=AgentConfigHistoryResponse)
async def history(request: Request, state: AppState | None = Depends(get_state_or_none)):  # noqa: B008
    """The newest 50 revisions, newest first."""
    if state is None:
        return _unconfigured(request)
    cid = correlation_id_of(request)
    try:
        revisions = _read_store(state, cid, lambda store: store.history())
    except _Refused as e:
        return _refusal(request, e)
    current = revisions[0].revision if revisions else 0
    return AgentConfigHistoryResponse(current_revision=current, revisions=revisions,
                                      correlation_id=cid)


@router.get("/api/v1/agents/history/{revision}", response_model=AgentConfigRevisionResponse)
async def revision_detail(request: Request, revision: int,
                          state: AppState | None = Depends(get_state_or_none)):  # noqa: B008
    """One revision and the configuration it saved."""
    if state is None:
        return _unconfigured(request)
    cid = correlation_id_of(request)
    try:
        info, document = _revision(state, revision, cid)
    except _Refused as e:
        return _refusal(request, e)
    return AgentConfigRevisionResponse(info=info, document=document, correlation_id=cid)


@router.post("/api/v1/agents/revert", response_model=AgentCanvasResponse)
async def revert(request: Request, body: AgentConfigRevertRequest,
                 state: AppState | None = Depends(get_state_or_none)):  # noqa: B008
    """Save revision ``body.revision``'s configuration again, as a new revision."""
    if state is None:
        return _unconfigured(request)
    cid = correlation_id_of(request)
    try:
        nodes = await _nodes(state)
        _, old = _revision(state, body.revision, cid)
        document, adjusted = reconcile(nodes, old)
        snapshot = _current(state, cid)
        if not _changes_nothing(state, snapshot, document, body.expected_revision):
            changed = changed_agents(snapshot.document, document)
            _write(state, document, body.expected_revision, "revert", changed, cid)
        canvas = _canvas(state, _current(state, cid), nodes, cid)
    except _Refused as e:
        return _refusal(request, e)
    canvas.adjusted_agents = adjusted
    return canvas


@router.put("/api/v1/agents/{agent}", response_model=AgentCanvasResponse)
async def save_agent(request: Request, agent: str, body: AgentConfigUpdate,
                     state: AppState | None = Depends(get_state_or_none)):  # noqa: B008
    """Replace ``agent``'s whole override; an empty one resets it."""
    if state is None:
        return _unconfigured(request)
    cid = correlation_id_of(request)
    try:
        nodes = await _nodes(state)
        node = next((n for n in nodes if n.name == agent), None)
        if node is None:
            raise _Refused(422, ErrorCode.VALIDATION_ERROR, "That agent cannot be edited.")
        try:
            override = validate_override(node, body.override)
        except AgentConfigError as e:
            raise _Refused(422, ErrorCode.VALIDATION_ERROR, str(e)) from None
        snapshot = _current(state, cid)
        saved = dict(snapshot.document.agents)
        saved.pop(agent, None)
        if not is_empty(override):
            saved[agent] = override
        action = "reset" if is_empty(override) else "save"
        document = AgentConfigDocument(agents=saved)
        if not _changes_nothing(state, snapshot, document, body.expected_revision):
            _write(state, document, body.expected_revision, action, [agent], cid)
        return _canvas(state, _current(state, cid), nodes, cid)
    except _Refused as e:
        return _refusal(request, e)


@router.delete("/api/v1/agents/{agent}", response_model=AgentCanvasResponse)
async def reset_agent(request: Request, agent: str, expected_revision: int = Query(...),  # noqa: B008
                      state: AppState | None = Depends(get_state_or_none)):  # noqa: B008
    """Drop ``agent``'s saved edits, so it follows the code again."""
    return await _reset(request, state, expected_revision, agent)


@router.delete("/api/v1/agents", response_model=AgentCanvasResponse)
async def reset_all(request: Request, expected_revision: int = Query(...),  # noqa: B008
                    state: AppState | None = Depends(get_state_or_none)):  # noqa: B008
    """Drop every saved edit."""
    return await _reset(request, state, expected_revision, None)


async def _reset(request: Request, state: AppState | None, expected: int, agent: str | None):
    if state is None:
        return _unconfigured(request)
    cid = correlation_id_of(request)
    try:
        nodes = await _nodes(state)
        if agent is not None and agent not in {n.name for n in nodes}:
            raise _Refused(422, ErrorCode.VALIDATION_ERROR, "Unknown agent.")
        snapshot = _current(state, cid)
        saved: dict[str, AgentOverride] = dict(snapshot.document.agents)
        changed = [agent] if agent is not None else sorted(saved)
        for name in changed:
            saved.pop(name, None)
        action = "reset" if agent is not None else "reset_all"
        document = AgentConfigDocument(agents=saved)
        if not _changes_nothing(state, snapshot, document, expected):
            _write(state, document, expected, action, changed, cid)
        return _canvas(state, _current(state, cid), nodes, cid)
    except _Refused as e:
        return _refusal(request, e)
