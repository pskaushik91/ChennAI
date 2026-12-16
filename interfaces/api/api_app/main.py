"""Public ChennAI query API (port 8400): wiring only (refactor plan T6.1).

A thin transport/validation layer over the orchestrator, reached only through ``agents.public``.
State lives on ``app.state`` (``deps``); one turn is ``chat_service``; the contract mapping is
``response``. Nothing imports this module — ``app`` is the uvicorn target.
"""

from __future__ import annotations

from chennai_platform.shared.config import allowed_models
from chennai_platform.shared.service import install_common
from chennai_platform.shared.settings import load_settings
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api_app.deps import lifespan, ready_checks
from api_app.routes import agents, chat, conversations, meta


def create_app() -> FastAPI:
    allowed_models()  # BUG-9 (T1.2): an empty [selectable].models is a startup error
    app = FastAPI(title="ChennAI Query API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=list(load_settings().cors_origins),
                       allow_methods=["*"], allow_headers=["*"])
    # The API keeps its own 422 message and a null ``details`` (T2.1: its body is unchanged).
    install_common(app, "chennai-api", ready_checks=ready_checks(app),
                   validation_message="Invalid chat request.", validation_details=False)
    for module in (meta, chat, conversations, agents):
        app.include_router(module.router)
    return app


app = create_app()
