"""Transport-neutral tool execution shared by the HTTP surface and the stdio MCP server.

Both transports (P24) call ``execute_tool`` so behaviour — scoping, input validation,
upstream calls, response schema validation, structured errors, audit records — is identical
by construction. HTTP↔stdio payload parity is therefore a property of this module.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx
from chennai_platform.contracts.errors import ErrorCode
from chennai_platform.observability import get_logger
from chennai_platform.shared import CORRELATION_HEADER
from chennai_platform.shared.errors import (
    MalformedUpstreamError,
    NotFoundError,
    ScopeError,
    UpstreamUnavailableError,
    ValidationError,
)
from chennai_platform.shared.settings import load_settings
from pydantic import ValidationError as PydanticValidationError

from .registry import TOOLS, agent_can_call

logger = get_logger("mcp-gateway")


@dataclass
class ToolOutcome:
    """A successful invocation or a faithfully propagated upstream error."""

    status_code: int
    body: dict[str, Any]  # {"tool", "data"} on success; {"error": {...}} on upstream error


async def execute_tool(
    tool_name: str,
    arguments: dict[str, Any],
    agent: Optional[str],
    correlation_id: str,
    fault: Optional[str] = None,
) -> ToolOutcome:
    """Validate, scope-check, call the upstream service, and schema-validate the result.

    Raises ChennAIError subclasses for gateway-side failures (unknown tool, scope denied,
    bad input, upstream unreachable, malformed upstream); returns a ToolOutcome otherwise.
    """
    started = time.monotonic()
    cid = correlation_id

    spec = TOOLS.get(tool_name)
    if spec is None:
        _audit(agent, tool_name, "unknown_tool", started, cid)
        raise NotFoundError(f"Unknown tool '{tool_name}'.", details={"tool": tool_name})

    # Scope guard (accidental out-of-scope use; not a security control).
    if not agent_can_call(agent, spec):
        _audit(agent, tool_name, "scope_denied", started, cid)
        raise ScopeError(
            f"Agent '{agent}' is not permitted to call '{tool_name}'.",
            details={"agent": agent, "tool": tool_name, "domain": spec.domain},
        )

    # Validate typed input.
    try:
        parsed = spec.input_model.model_validate(arguments)
    except PydanticValidationError as e:
        _audit(agent, tool_name, "bad_input", started, cid)
        raise ValidationError(
            f"Invalid arguments for '{tool_name}'.", details={"errors": e.errors(include_url=False)}
        ) from e

    path = spec.path_builder(parsed) if spec.path_builder else spec.path
    url = spec.base_url + path
    params = spec.query_builder(parsed)
    headers = {CORRELATION_HEADER: cid}
    # Forward the debug fault header to the upstream so F1/F4 can be driven end-to-end.
    if fault:
        from chennai_platform.contracts.faults import FAULT_HEADER

        headers[FAULT_HEADER] = fault
    try:
        async with httpx.AsyncClient(timeout=load_settings().timeouts.gateway_upstream) as client:
            resp = await client.get(url, params=params, headers=headers)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.TransportError) as e:
        _audit(agent, tool_name, "upstream_unavailable", started, cid)
        raise UpstreamUnavailableError(
            f"Source system '{spec.source_system}' is unavailable.",
            details={"tool": tool_name, "source_system": spec.source_system, "reason": type(e).__name__},
        ) from e

    if resp.status_code >= 400:
        # Propagate the upstream structured error faithfully.
        payload = _safe_json(resp)
        code, message = _extract_error(payload, resp.status_code)
        _audit(agent, tool_name, f"upstream_error:{code}", started, cid)
        return ToolOutcome(
            status_code=resp.status_code,
            body={"error": {"code": code, "message": message, "correlation_id": cid,
                            "details": {"tool": tool_name}}},
        )

    # Validate upstream response against the contract model.
    try:
        validated = spec.output_model.model_validate(resp.json())
    except (PydanticValidationError, ValueError) as e:
        _audit(agent, tool_name, "malformed_upstream", started, cid)
        raise MalformedUpstreamError(
            f"Source system '{spec.source_system}' returned a schema-invalid response.",
            details={"tool": tool_name, "source_system": spec.source_system},
        ) from e

    _audit(agent, tool_name, "ok", started, cid)
    return ToolOutcome(status_code=200, body={"tool": tool_name, "data": validated.model_dump()})


def _audit(caller: Optional[str], tool: str, outcome: str, started: float, cid: str) -> None:
    duration_ms = round((time.monotonic() - started) * 1000, 1)
    logger.info(
        "audit caller=%s tool=%s outcome=%s duration_ms=%s",
        caller or "-", tool, outcome, duration_ms, extra={"correlation_id": cid},
    )


def _safe_json(resp: httpx.Response) -> dict:
    try:
        return resp.json()
    except ValueError:
        return {}


def _extract_error(payload: dict, status_code: int) -> tuple[str, str]:
    err = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(err, dict) and "code" in err:
        return str(err.get("code")), str(err.get("message", "upstream error"))
    default = ErrorCode.NOT_FOUND.value if status_code == 404 else ErrorCode.UPSTREAM_UNAVAILABLE.value
    return default, f"Upstream returned HTTP {status_code}."
