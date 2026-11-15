"""The API's per-process state, held on ``app.state`` (T6.1, R-34).

One ``AppState`` per app: the agent runtime (every agent-side client, built once — T5.6), the chat
memory, and the config it was built from. The lifespan builds it at startup and closes it at
shutdown; a request that finds none (startup warm-up failed, or a ``TestClient`` used without
``with``) builds it lazily. A failed build is not cached, so the next request retries.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from chennai_platform.observability import get_logger
from chennai_platform.shared.config import Config, load_config
from chennai_platform.shared.settings import Settings, load_settings
from fastapi import FastAPI, Request

from agentconfig import AgentConfigStore
from agents.public import AgentRuntime, agent_loaded, build_runtime, preload_all
from memory import ConversationMemory

logger = get_logger("chennai-api")


@dataclass
class AppState:
    runtime: AgentRuntime
    memory: ConversationMemory | None
    config: Config
    settings: Settings
    # Saved Agent Canvas edits (P81). None means no store: every turn runs on the code defaults
    # and the canvas reports ``store_available=false``.
    agent_config: AgentConfigStore | None = None


def _agent_config_store() -> AgentConfigStore | None:
    """The store is optional: one that cannot open must never stop the API answering."""
    try:
        return AgentConfigStore()
    except Exception as e:  # noqa: BLE001
        logger.info("agent config store unavailable: %s", type(e).__name__)
        return None


def build_state() -> AppState:
    """Raises when the LLM config is missing; nothing is built in that case."""
    settings, config = load_settings(), load_config()
    return AppState(runtime=build_runtime(config, settings), memory=ConversationMemory(),
                    config=config, settings=settings, agent_config=_agent_config_store())


def state_of(app: FastAPI) -> AppState:
    state = getattr(app.state, "chennai", None)
    if state is None:
        state = app.state.chennai = build_state()
    return state


def get_state(request: Request) -> AppState:
    """``Depends`` target. Raises when the API is unconfigured."""
    return state_of(request.app)


def get_state_or_none(request: Request) -> AppState | None:
    """``Depends`` target for routes that degrade instead of failing when unconfigured."""
    try:
        return state_of(request.app)
    except Exception as e:  # noqa: BLE001 — unconfigured is a state; the caller degrades
        logger.info("api state unavailable: %s", type(e).__name__)
        return None


async def _close(state: AppState) -> None:
    # The stdio gateway client holds one server subprocess per agent (P47); the sync libSQL
    # memory client keeps a background thread (memory/CLAUDE.md). Shutdown never raises.
    try:
        await state.runtime.aclose()
    except Exception:  # noqa: BLE001
        logger.info("gateway shutdown incomplete", exc_info=False)
    for name, closable in (("memory", state.memory), ("agent config", state.agent_config)):
        if closable is None:
            continue
        try:
            closable.close()
        except Exception:  # noqa: BLE001
            logger.info("%s shutdown incomplete", name, exc_info=False)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Warm the state up front and close it cleanly. Warm-up is best-effort: a cold dependency
    must never stop the API from coming up — requests then build the state lazily."""
    try:
        state_of(app)
        preload_all()
    except Exception:  # noqa: BLE001 — warmup is an optimisation, never a startup gate
        logger.info("startup warmup skipped", exc_info=False)
    try:
        yield
    finally:
        state = getattr(app.state, "chennai", None)
        if state is not None:
            await _close(state)


def ready_checks(app: FastAPI) -> dict:
    """The API's three readiness probes, resolved lazily against ``app``'s state.

    The gateway probe reuses the runtime's one client instead of spawning one per call (BUG-2), so
    an unconfigured API reports it False too. ``install_common`` logs a probe that raises (BUG-12).
    """
    async def gateway() -> bool:
        return (await state_of(app).runtime.ready())["gateway"]

    return {"agent_loaded": agent_loaded, "config": lambda: bool(load_config()), "gateway": gateway}
