"""The one client the live scripts use to reach the public API (refactor plan T1.4, R-16; P66).

``live_smoke.py`` and ``eval_live.py`` each used to hard-code ``http://127.0.0.1:8400``, open their own
``httpx`` calls and repeat the same health preamble. The base URL now comes from
``config/services.toml`` (``API_BASE_URL`` overrides it), and this is the only script module that
imports ``httpx`` (tests/structure/test_single_client.py).
"""

from __future__ import annotations

import sys
from typing import Any

import httpx
from chennai_platform.shared.settings import load_settings

_HEALTH_TIMEOUT = 3.0


def api_base() -> str:
    return load_settings().url("chennai-api").rstrip("/")


def require_stack() -> dict[str, Any]:
    """``GET /health`` on the API, or exit 1 telling the reader to run ``make dev-up``."""
    try:
        health = httpx.get(f"{api_base()}/health", timeout=_HEALTH_TIMEOUT).json()
    except httpx.HTTPError as exc:
        print(f"  ✗ API not reachable at {api_base()} ({type(exc).__name__}); "
              "run `make dev-up` first.")
        sys.exit(1)
    assert health.get("service") == "chennai-api"
    return health


def get_agent_canvas() -> dict[str, Any]:
    """``GET /api/v1/agents`` — the saved Agent Canvas configuration this run will answer under."""
    resp = httpx.get(f"{api_base()}/api/v1/agents", timeout=30.0)
    resp.raise_for_status()
    return resp.json()


def post_chat_raw(payload: dict[str, Any], timeout: float) -> httpx.Response:
    """``POST /api/v1/chat``, returning the response (for status and raw-text leak checks)."""
    return httpx.post(f"{api_base()}/api/v1/chat", json=payload, timeout=timeout)


def post_chat(payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    """``POST /api/v1/chat`` and return the parsed ``ChatResponse`` body."""
    return post_chat_raw(payload, timeout).json()


def stream_chat(payload: dict[str, Any], timeout: float) -> str:
    """``POST /api/v1/chat/stream`` and return the whole SSE body as text (raises on HTTP errors)."""
    with httpx.stream("POST", f"{api_base()}/api/v1/chat/stream", json=payload,
                      timeout=timeout) as resp:
        resp.raise_for_status()
        return "".join(resp.iter_text())
