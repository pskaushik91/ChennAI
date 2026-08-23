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
  (``{"tool": ..., "data": ...}``); failures raise, which MCP surfaces as an ``isError``
  result whose text is the same structured error JSON the HTTP surface returns.

stdout is reserved for JSON-RPC; the gateway audit logger is redirected to stderr.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys

import mcp.types as types
from chennai_platform.shared import new_correlation_id
from chennai_platform.shared.errors import ChennAIError
from mcp.server import Server
from mcp.server.stdio import stdio_server

from .invoke import execute_tool
from .registry import TOOL_NAME_RE, TOOLS, scoped_tools

# stdout carries the JSON-RPC stream — push all gateway logging to stderr.
for _name in ("mcp-gateway",):
    _lg = logging.getLogger(_name)
    for _h in _lg.handlers:
        if isinstance(_h, logging.StreamHandler):
            _h.setStream(sys.stderr)

# Enforce the namespacing regex for every registered tool at import time (same as HTTP).
for _tool_name in TOOLS:
    assert TOOL_NAME_RE.match(_tool_name), f"tool name violates namespacing rule: {_tool_name}"

AGENT = os.environ.get("GATEWAY_AGENT") or None

server: Server = Server("chennai-shared-gateway")


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    """Discovery: the same descriptors as HTTP /tools, scoped by GATEWAY_AGENT."""
    return [
        types.Tool(
            name=spec.name,
            description=spec.description,
            inputSchema=spec.input_model.model_json_schema(),
        )
        for spec in scoped_tools(AGENT)
    ]


def _correlation_id() -> str:
    """This call's correlation ID: request ``_meta`` first, then env, then a fresh one.

    Reading it from the process env alone was safe only while a server process handled exactly
    one call. With a persistent client session one process now serves many turns, so an env-only
    read would stamp every later audit record with the FIRST turn's ID and silently break the
    end-to-end trace (UI -> API -> orchestrator -> agent -> MCP tool -> service).
    """
    try:
        meta = server.request_context.meta  # LookupError outside a request context
    except LookupError:
        meta = None
    cid = getattr(meta, "correlationId", None) if meta is not None else None
    return cid or os.environ.get("GATEWAY_CORRELATION_ID") or new_correlation_id()


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    cid = _correlation_id()
    try:
        outcome = await execute_tool(name, arguments or {}, AGENT, cid)
    except ChennAIError as exc:
        # Same structured error body as the HTTP surface, surfaced as an MCP tool error.
        raise RuntimeError(json.dumps(exc.to_error_response(cid).model_dump())) from exc
    if outcome.status_code >= 400:
        raise RuntimeError(json.dumps(outcome.body))
    return [types.TextContent(type="text", text=json.dumps(outcome.body))]


async def _run() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
