"""The one place httpx clients are built and HTTP responses are read (refactor plan T2.2, R-16).

Clients are **per call** (P45): a cached ``httpx.AsyncClient`` binds to the event loop that built it
and raised a real cross-loop ``RuntimeError``. Centralising construction here means pooling, if it
ever returns, changes one function.
"""

from __future__ import annotations

from typing import Any

import httpx

from chennai_platform.contracts.errors import ErrorCode
from chennai_platform.contracts.faults import FAULT_HEADER
from chennai_platform.shared.correlation import CORRELATION_HEADER


def async_client(timeout: float) -> httpx.AsyncClient:
    """A fresh async client; use as ``async with async_client(t) as c:`` — one per call (P45)."""
    return httpx.AsyncClient(timeout=timeout)


def sync_client(timeout: float) -> httpx.Client:
    """A fresh sync client (offline tools such as ingestion)."""
    return httpx.Client(timeout=timeout)


def safe_json(resp: httpx.Response) -> dict[str, Any]:
    """The JSON body as a dict, or ``{}`` for a non-JSON or non-object body."""
    try:
        body = resp.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def correlation_headers(correlation_id: str, fault: str | None = None) -> dict[str, str]:
    """``X-Correlation-ID`` plus, when driving F1/F4, the debug fault header (P17)."""
    headers = {CORRELATION_HEADER: correlation_id}
    if fault:
        headers[FAULT_HEADER] = fault
    return headers


def parse_error(body: dict[str, Any], status_code: int) -> tuple[str, str]:
    """``(code, message)`` from a canonical error envelope, else a status-derived default."""
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict) and "code" in err:
        return str(err.get("code")), str(err.get("message", "upstream error"))
    default = ErrorCode.NOT_FOUND.value if status_code == 404 else ErrorCode.UPSTREAM_UNAVAILABLE.value
    return default, f"Upstream returned HTTP {status_code}."
