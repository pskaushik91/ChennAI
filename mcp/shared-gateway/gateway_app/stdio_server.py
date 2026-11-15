"""stdio (JSON-RPC) MCP server for the shared gateway — decision P24.

Wraps the SAME tool registry/scoping/execution core as the HTTP surface (``invoke.py``)
in a real MCP server (official ``mcp`` Python SDK) over stdio. Run one process per agent:

    GATEWAY_AGENT=<agent-name> python -m gateway_app.stdio_server

- ``GATEWAY_AGENT`` (optional) fixes the caller identity for the scope guard; unset means
  an unscoped caller (discovery/tests) exactly like the HTTP surface's ``agent=None``.
- The correlation ID travels **per call** in the MCP request's ``_meta.correlationId``, the
  stdio analogue of the HTTP surface's per-request ``X-Correlation-ID`` header. A long-lived
  session serves many turns, so it must not be a process-level constant.
  ``GATEWAY_CORRELATION_ID`` (optional) remains as the fallback for a single-turn process.
- Tool results are returned as JSON text content with the same body as the HTTP surface
  (``{"tool": ..., "data": ...}``); a failure is returned as an ``isError`` ``CallToolResult``
  whose text is exactly the structured error JSON the HTTP surface returns (T4.5, R-38). Before,
  failures raised and the SDK prefixed the JSON with prose, so the client had to brace-scan it.

Both variables are read through ``load_settings()`` in :func:`main` and handed to
:func:`build_server` — nothing is read or built at import (T2.4, R-34). stdout is reserved for
JSON-RPC; the gateway audit logger is redirected to stderr before the server starts.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys

import mcp.types as types
from chennai_platform.shared import new_correlation_id
from chennai_platform.shared.errors import ChennAIError
from chennai_platform.shared.settings import load_settings
from mcp.server import Server
from mcp.server.stdio import stdio_server

from .invoke import execute_tool
from .registry import TOOL_NAME_RE, TOOLS, scoped_tools


def _logs_to_stderr() -> None:
    """stdout carries the JSON-RPC stream — push all gateway logging to stderr."""
    for name in ("mcp-gateway",):
        for handler in logging.getLogger(name).handlers:
            if isinstance(handler, logging.StreamHandler):
                handler.setStream(sys.stderr)


def build_server(agent: str | None, correlation_fallback: str | None = None) -> Server:
    """An MCP server scoped to caller ``agent`` (``None`` = unscoped, like HTTP ``agent=None``)."""
    # Enforce the namespacing regex for every registered tool (same as HTTP).
    for tool_name in TOOLS:
        assert TOOL_NAME_RE.match(tool_name), f"tool name violates namespacing rule: {tool_name}"

    server: Server = Server("chennai-shared-gateway")

    @server.list_tools()
    async def list_tools() -> list[types.Tool]:
        """Discovery: the same descriptors as HTTP /tools, scoped by the caller identity."""
        return [
            types.Tool(name=spec.name, description=spec.description,
                       inputSchema=spec.input_model.model_json_schema())
            for spec in scoped_tools(agent)
        ]

    def correlation_id() -> str:
        """This call's correlation ID: request ``_meta`` first, then the fallback, then a fresh one.

        A fallback alone was safe only while a server process handled exactly one call. With a
        persistent client session one process serves many turns, so a process-level value would
        stamp every later audit record with the FIRST turn's ID and silently break the end-to-end
        trace (UI -> API -> orchestrator -> agent -> MCP tool -> service).
        """
        try:
            meta = server.request_context.meta  # LookupError outside a request context
        except LookupError:
            meta = None
        cid = getattr(meta, "correlationId", None) if meta is not None else None
        return cid or correlation_fallback or new_correlation_id()

    @server.call_tool()
    async def call_tool(name: str, arguments: dict) -> list[types.TextContent] | types.CallToolResult:
        cid = correlation_id()
        try:
            outcome = await execute_tool(name, arguments or {}, agent, cid)
        except ChennAIError as exc:
            # Same structured error body as the HTTP surface, as an MCP tool error.
            return _tool_error(exc.to_body(cid))
        if outcome.status_code >= 400:
            return _tool_error(outcome.body)
        return [types.TextContent(type="text", text=json.dumps(outcome.body))]

    return server


def _tool_error(body: dict) -> types.CallToolResult:
    """An ``isError`` result whose text is the bare error envelope — no prose around it."""
    return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(body))],
                                isError=True)


async def _run(server: Server) -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> None:
    _logs_to_stderr()
    settings = load_settings()
    asyncio.run(_run(build_server(settings.gateway_agent, settings.gateway_correlation_id)))


if __name__ == "__main__":
    main()
