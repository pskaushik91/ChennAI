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
from chennai_platform.observability import get_logger
from chennai_platform.shared.errors import (
    MalformedUpstreamError,
    NotFoundError,
    ScopeError,
    UpstreamUnavailableError,
    ValidationError,
    error_body,
)
from chennai_platform.shared.http import async_client, correlation_headers, parse_error, safe_json
from chennai_platform.shared.settings import load_settings
from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from .registry import TOOLS, ToolSpec, agent_can_call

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
    Each step writes exactly one audit record when it ends the call (T2.4).
    """
    call = _Call(tool_name, agent, correlation_id, time.monotonic())
    spec = _lookup(call)
    parsed = _parse_input(call, spec, arguments)
    resp = await _call_upstream(call, spec, parsed, fault)
    return _to_outcome(call, spec, resp)


@dataclass(frozen=True)
class _Call:
    """Who is calling what, for the audit record every step may write."""

    tool: str
    agent: Optional[str]
    cid: str
    started: float

    def audit(self, outcome: str) -> None:
        _audit(self.agent, self.tool, outcome, self.started, self.cid)


def _lookup(call: _Call) -> ToolSpec:
    """The registered tool, if the caller's scope allows it (accidental misuse, not security)."""
    spec = TOOLS.get(call.tool)
    if spec is None:
        call.audit("unknown_tool")
        raise NotFoundError(f"Unknown tool '{call.tool}'.", details={"tool": call.tool})
    if not agent_can_call(call.agent, spec):
        call.audit("scope_denied")
        raise ScopeError(
            f"Agent '{call.agent}' is not permitted to call '{call.tool}'.",
            details={"agent": call.agent, "tool": call.tool, "domain": spec.domain},
        )
    return spec


def _parse_input(call: _Call, spec: ToolSpec, arguments: dict[str, Any]) -> BaseModel:
    try:
        return spec.input_model.model_validate(arguments)
    except PydanticValidationError as e:
        call.audit("bad_input")
        raise ValidationError(
            f"Invalid arguments for '{call.tool}'.", details={"errors": e.errors(include_url=False)}
        ) from e


async def _call_upstream(call: _Call, spec: ToolSpec, parsed: BaseModel,
                         fault: Optional[str]) -> httpx.Response:
    path = spec.path_builder(parsed) if spec.path_builder else spec.path
    # The debug fault header is forwarded so F1/F4 can be driven end-to-end.
    headers = correlation_headers(call.cid, fault)
    try:
        async with async_client(load_settings().timeouts.gateway_upstream) as client:
            return await client.get(spec.base_url + path, params=spec.query_builder(parsed),
                                    headers=headers)
    except httpx.TransportError as e:  # ConnectError, ConnectTimeout, ReadTimeout, ...
        call.audit("upstream_unavailable")
        raise UpstreamUnavailableError(
            f"Source system '{spec.source_system}' is unavailable.",
            details={"tool": call.tool, "source_system": spec.source_system,
                     "reason": type(e).__name__},
        ) from e


def _to_outcome(call: _Call, spec: ToolSpec, resp: httpx.Response) -> ToolOutcome:
    if resp.status_code >= 400:
        # Propagate the upstream structured error faithfully.
        code, message = parse_error(safe_json(resp), resp.status_code)
        call.audit(f"upstream_error:{code}")
        return ToolOutcome(status_code=resp.status_code,
                           body=error_body(code, message, call.cid, {"tool": call.tool}))
    # Validate the upstream response against the contract model.
    try:
        validated = spec.output_model.model_validate(resp.json())
    except (PydanticValidationError, ValueError) as e:
        call.audit("malformed_upstream")
        raise MalformedUpstreamError(
            f"Source system '{spec.source_system}' returned a schema-invalid response.",
            details={"tool": call.tool, "source_system": spec.source_system},
        ) from e
    call.audit("ok")
    return ToolOutcome(status_code=200, body={"tool": call.tool, "data": validated.model_dump()})


def _audit(caller: Optional[str], tool: str, outcome: str, started: float, cid: str) -> None:
    duration_ms = round((time.monotonic() - started) * 1000, 1)
    logger.info(
        "audit caller=%s tool=%s outcome=%s duration_ms=%s",
        caller or "-", tool, outcome, duration_ms, extra={"correlation_id": cid},
    )
