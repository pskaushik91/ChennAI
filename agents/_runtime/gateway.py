"""Gateway clients for agents — the only data path to source systems.

Two transports (decision P24), selected by ``GATEWAY_TRANSPORT`` (default ``http``):

- ``http``  — the Phase-1/2 JSON tool surface on port 8300 (kept for tests).
- ``stdio`` — a real MCP (JSON-RPC over stdio) client that spawns the shared gateway's
  stdio server per call with the agent identity in ``GATEWAY_AGENT``, preserving the
  scope guard, namespacing, envelopes, and structured errors bit-for-bit (both
  transports share the gateway's ``execute_tool`` core).

Both clients expose the same interface (``list_tools``/``invoke``), so the agent
runtime, grounding guard, and provenance handling are transport-agnostic.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

GATEWAY_BASE_URL = os.environ.get("GATEWAY_BASE_URL", "http://127.0.0.1:8300")
GATEWAY_TRANSPORT_ENV = "GATEWAY_TRANSPORT"


@dataclass
class ToolInvocation:
    """Outcome of one gateway tool call."""

    tool: str
    ok: bool
    data: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None


class GatewayToolClient:
    """Thin wrapper over the gateway's discovery + execution HTTP endpoints."""

    def __init__(self, base_url: str = GATEWAY_BASE_URL, timeout: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def list_tools(self, agent: str | None = None) -> list[dict[str, Any]]:
        params = {"agent": agent} if agent else {}
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(f"{self.base_url}/tools", params=params)
            resp.raise_for_status()
            return resp.json()["tools"]

    def invoke(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        agent: str | None,
        correlation_id: str,
    ) -> ToolInvocation:
        payload = {"agent": agent, "arguments": arguments, "correlation_id": correlation_id}
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{self.base_url}/tools/{tool_name}/invoke",
                    json=payload,
                    headers={"X-Correlation-ID": correlation_id},
                )
        except httpx.HTTPError as e:
            return ToolInvocation(
                tool=tool_name, ok=False, error_code="UPSTREAM_UNAVAILABLE",
                error_message=f"gateway unreachable: {type(e).__name__}",
            )
        body = _safe_json(resp)
        if resp.status_code == 200 and "data" in body:
            return ToolInvocation(tool=tool_name, ok=True, data=body["data"])
        err = body.get("error", {}) if isinstance(body, dict) else {}
        return ToolInvocation(
            tool=tool_name,
            ok=False,
            error_code=err.get("code", "UPSTREAM_UNAVAILABLE"),
            error_message=err.get("message", f"HTTP {resp.status_code}"),
        )


def _safe_json(resp: httpx.Response) -> dict:
    try:
        return resp.json()
    except ValueError:
        return {}


class StdioGatewayToolClient:
    """MCP stdio client (P24): spawns the shared gateway's stdio server per call.

    The agent identity travels in the server's ``GATEWAY_AGENT`` env (the scope guard
    runs server-side, same as HTTP); the correlation ID in ``GATEWAY_CORRELATION_ID``.
    """

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout
        self._root = Path(__file__).resolve().parents[2]
        self._gateway_dir = self._root / "mcp" / "shared-gateway"

    def _server_params(self, agent: str | None, correlation_id: str | None = None):
        from mcp import StdioServerParameters

        env = dict(os.environ)
        env["PYTHONPATH"] = str(self._root) + os.pathsep + env.get("PYTHONPATH", "")
        if agent:
            env["GATEWAY_AGENT"] = agent
        else:
            env.pop("GATEWAY_AGENT", None)
        if correlation_id:
            env["GATEWAY_CORRELATION_ID"] = correlation_id
        return StdioServerParameters(
            command=sys.executable,
            args=["-m", "gateway_app.stdio_server"],
            env=env,
            cwd=str(self._gateway_dir),
        )

    async def _with_session(self, params, fn):
        from mcp import ClientSession
        from mcp.client.stdio import stdio_client

        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                return await asyncio.wait_for(fn(session), timeout=self.timeout)

    def _run(self, params, fn):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self._with_session(params, fn))
        # Called from sync code that is itself running on an event loop (e.g. an async
        # FastAPI endpoint driving the sync agent loop): run the MCP session on its own
        # loop in a worker thread instead of asyncio.run (which would raise here).
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            return ex.submit(asyncio.run, self._with_session(params, fn)).result()

    def list_tools(self, agent: str | None = None) -> list[dict[str, Any]]:
        async def _list(session):
            result = await session.list_tools()
            return [
                {"name": t.name, "description": t.description or "", "input_schema": t.inputSchema}
                for t in result.tools
            ]

        return self._run(self._server_params(agent), _list)

    def invoke(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        agent: str | None,
        correlation_id: str,
    ) -> ToolInvocation:
        async def _call(session):
            return await session.call_tool(tool_name, arguments)

        try:
            result = self._run(self._server_params(agent, correlation_id), _call)
        except Exception as e:  # server spawn/protocol failure == gateway unreachable
            return ToolInvocation(
                tool=tool_name, ok=False, error_code="UPSTREAM_UNAVAILABLE",
                error_message=f"stdio MCP gateway unreachable: {type(e).__name__}",
            )
        text = ""
        for item in result.content:
            if getattr(item, "type", None) == "text":
                text = item.text
                break
        body = _parse_json_text(text)
        if result.isError:
            err = body.get("error", {}) if isinstance(body, dict) else {}
            code = err.get("code")
            if code is None:
                # The MCP SDK pre-validates arguments against the declared input schema and
                # rejects with its own text before our handler runs — same semantics as the
                # gateway's own input validation.
                code = "VALIDATION_ERROR" if "validation error" in text.lower() else "UPSTREAM_UNAVAILABLE"
            return ToolInvocation(
                tool=tool_name, ok=False,
                error_code=code,
                error_message=err.get("message", text or "stdio MCP tool error"),
            )
        if isinstance(body, dict) and "data" in body:
            return ToolInvocation(tool=tool_name, ok=True, data=body["data"])
        return ToolInvocation(
            tool=tool_name, ok=False, error_code="MALFORMED_UPSTREAM",
            error_message="stdio MCP result was not the expected tool payload",
        )


def _parse_json_text(text: str) -> dict:
    """Parse a JSON object out of MCP text content (errors arrive as 'Error executing…: {json}')."""
    if not text:
        return {}
    try:
        return json.loads(text)
    except ValueError:
        start = text.find("{")
        if start >= 0:
            try:
                return json.loads(text[start:])
            except ValueError:
                return {}
        return {}


def make_gateway_client() -> "GatewayToolClient | StdioGatewayToolClient":
    """Transport-selected gateway client (P24): GATEWAY_TRANSPORT=stdio|http (default http)."""
    transport = os.environ.get(GATEWAY_TRANSPORT_ENV, "http").strip().lower()
    if transport == "stdio":
        return StdioGatewayToolClient()
    return GatewayToolClient()
