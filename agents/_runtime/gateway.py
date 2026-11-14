"""Gateway clients for agents — the only data path to source systems.

Two transports (decision P24), selected by ``GATEWAY_TRANSPORT`` (default ``http``):

- ``http``  — the Phase-1/2 JSON tool surface on port 8300 (kept for tests).
- ``stdio`` — a real MCP (JSON-RPC over stdio) client holding one **persistent** session per
  agent identity (``GATEWAY_AGENT``), preserving the scope guard, namespacing, envelopes,
  and structured errors bit-for-bit (both transports share the gateway's ``execute_tool``
  core). The correlation ID travels per call in the request's ``_meta``, the stdio analogue
  of HTTP's ``X-Correlation-ID`` header.

Both clients expose the same interface (``list_tools``/``invoke``), so the agent
runtime, grounding guard, and provenance handling are transport-agnostic.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from chennai_platform.contracts import ErrorCode
from chennai_platform.shared.settings import load_settings


@dataclass
class ToolInvocation:
    """Outcome of one gateway tool call.

    ``arguments`` and ``duration_ms`` (P58) are stamped by the caller in ``loop.py`` once, after
    the call returns — not inside the two transport clients, which would duplicate the logic.
    """

    tool: str
    ok: bool
    data: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    arguments: dict[str, Any] | None = None
    duration_ms: float | None = None


class GatewayToolClient:
    """Thin wrapper over the gateway's discovery + execution HTTP endpoints."""

    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        # Settings are read here, at construction, never at import (P66).
        settings = load_settings()
        self.base_url = (base_url or settings.url("mcp-gateway")).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.timeouts.gateway_http

    async def list_tools(self, agent: str | None = None) -> list[dict[str, Any]]:
        params = {"agent": agent} if agent else {}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/tools", params=params)
            resp.raise_for_status()
            return resp.json()["tools"]

    async def invoke(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        agent: str | None,
        correlation_id: str,
    ) -> ToolInvocation:
        payload = {"agent": agent, "arguments": arguments, "correlation_id": correlation_id}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/tools/{tool_name}/invoke",
                    json=payload,
                    headers={"X-Correlation-ID": correlation_id},
                )
        except httpx.HTTPError as e:
            return ToolInvocation(
                tool=tool_name, ok=False, error_code=ErrorCode.UPSTREAM_UNAVAILABLE.value,
                error_message=f"gateway unreachable: {type(e).__name__}",
            )
        body = _safe_json(resp)
        if resp.status_code == 200 and "data" in body:
            return ToolInvocation(tool=tool_name, ok=True, data=body["data"])
        err = body.get("error", {}) if isinstance(body, dict) else {}
        return ToolInvocation(
            tool=tool_name,
            ok=False,
            error_code=err.get("code", ErrorCode.UPSTREAM_UNAVAILABLE.value),
            error_message=err.get("message", f"HTTP {resp.status_code}"),
        )

    async def aclose(self) -> None:
        """No-op: this client opens a short-lived httpx client per call.

        Present so callers (the API lifespan) can shut either transport down identically.
        """


def _safe_json(resp: httpx.Response) -> dict:
    try:
        return resp.json()
    except ValueError:
        return {}


class _StdioSession:
    """One live MCP session plus the task that owns its context managers.

    ``stdio_client``/``ClientSession`` are anyio context managers, and anyio requires the task
    that *enters* a cancel scope to be the task that *exits* it. Request handlers and a shutdown
    hook are always different tasks, so the managers cannot simply be held on the client. Instead
    one owner task enters them, publishes the live session, and parks until told to stop —
    everybody else just borrows the session.
    """

    __slots__ = ("loop", "ready", "stop", "task", "tools")

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.ready: asyncio.Future = loop.create_future()
        self.stop = asyncio.Event()
        self.task: asyncio.Task | None = None
        self.tools: list[dict[str, Any]] | None = None  # discovery is cached; the registry is static


class StdioGatewayToolClient:
    """MCP stdio client (P24), holding one persistent session per agent identity.

    The agent identity travels in the server's ``GATEWAY_AGENT`` env — it is fixed for a server
    process by design, which makes it the natural pool key. The correlation ID travels per call
    in the MCP request's ``_meta``: one process now serves many turns, so it can no longer be a
    spawn-time constant without corrupting the end-to-end trace.

    Previously every ``list_tools``/``invoke`` spawned a fresh interpreter and re-ran the MCP
    handshake — six process spawns for a single specialist turn (deferred in P45).
    """

    def __init__(self, timeout: float | None = None) -> None:
        self.timeout = timeout if timeout is not None else load_settings().timeouts.gateway_stdio
        self._root = Path(__file__).resolve().parents[2]
        self._gateway_dir = self._root / "mcp" / "shared-gateway"
        # Never module-level: sessions, futures, locks and tasks all bind to the event loop that
        # created them (the trap documented at orchestrator.py for MAX_CONCURRENT_SPECIALISTS).
        self._sessions: dict[str | None, _StdioSession] = {}
        self._locks: dict[str | None, asyncio.Lock] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def _server_params(self, agent: str | None):
        from mcp import StdioServerParameters

        env = dict(os.environ)  # noqa: TID251 — the child inherits the whole environment, not a read
        env["PYTHONPATH"] = str(self._root) + os.pathsep + env.get("PYTHONPATH", "")
        if agent:
            env["GATEWAY_AGENT"] = agent
        else:
            env.pop("GATEWAY_AGENT", None)
        # No GATEWAY_CORRELATION_ID: a pooled session outlives the turn that created it, so the
        # ID is sent per call instead and this env fallback must not shadow it with a stale value.
        env.pop("GATEWAY_CORRELATION_ID", None)
        return StdioServerParameters(
            command=sys.executable,
            args=["-m", "gateway_app.stdio_server"],
            env=env,
            cwd=str(self._gateway_dir),
        )

    async def _own(self, agent: str | None, sess: _StdioSession) -> None:
        """Own one session's context managers start to finish. Never raises to the task."""
        from mcp.client.stdio import stdio_client

        from mcp import ClientSession

        try:
            async with stdio_client(self._server_params(agent)) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    if not sess.ready.done():
                        sess.ready.set_result(session)
                    await sess.stop.wait()
        except asyncio.CancelledError:
            if not sess.ready.done():
                sess.ready.cancel()
            raise
        except BaseException as exc:  # noqa: BLE001
            if not sess.ready.done():
                sess.ready.set_exception(exc)
            # Already-ready means the child died mid-life. Callers discover that on their next
            # call and drop the entry, which respawns. Swallowing here keeps the task from
            # finishing with an exception nobody ever retrieves.

    def _reset_if_loop_changed(self) -> None:
        """Sessions are bound to one event loop; a different loop means start over.

        Long-lived processes keep a single loop, but test suites run each case in a fresh one
        against a module-level client. Entries from a dead loop can neither be awaited nor closed
        from here; dropping the reference closes the child's stdin, which ends the server.
        """
        loop = asyncio.get_running_loop()
        if self._loop is not loop:
            self._loop = loop
            self._sessions = {}
            self._locks = {}

    def _forget(self, agent: str | None, sess: _StdioSession) -> None:
        if self._sessions.get(agent) is sess:
            self._sessions.pop(agent, None)
        sess.stop.set()
        if sess.task is not None and not sess.task.done():
            sess.task.cancel()

    async def _acquire(self, agent: str | None) -> tuple[_StdioSession, Any]:
        """Return this agent's live session, spawning it on first use."""
        self._reset_if_loop_changed()
        lock = self._locks.setdefault(agent, asyncio.Lock())
        async with lock:
            sess = self._sessions.get(agent)
            if sess is None or (sess.task is not None and sess.task.done()):
                sess = _StdioSession(asyncio.get_running_loop())
                sess.task = asyncio.create_task(self._own(agent, sess))
                self._sessions[agent] = sess
            try:
                # shield: a timeout here must not cancel the shared future out from under
                # another caller already waiting on the same session.
                session = await asyncio.wait_for(asyncio.shield(sess.ready), timeout=self.timeout)
            except BaseException:
                self._forget(agent, sess)
                raise
            return sess, session

    async def aclose(self) -> None:
        """Stop every owned session and wait for its child process to exit."""
        if self._loop is not None and self._loop is not asyncio.get_running_loop():
            self._sessions, self._locks = {}, {}  # another loop's sessions; nothing to await here
            return
        sessions = list(self._sessions.values())
        self._sessions, self._locks = {}, {}
        for sess in sessions:
            sess.stop.set()
        for sess in sessions:
            if sess.task is not None:
                with contextlib.suppress(BaseException):
                    await sess.task

    async def list_tools(self, agent: str | None = None) -> list[dict[str, Any]]:
        sess, session = await self._acquire(agent)
        if sess.tools is None:
            try:
                result = await asyncio.wait_for(session.list_tools(), timeout=self.timeout)
            except BaseException:
                self._forget(agent, sess)
                raise
            sess.tools = [
                {"name": t.name, "description": t.description or "", "input_schema": t.inputSchema}
                for t in result.tools
            ]
        return sess.tools

    async def invoke(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        agent: str | None,
        correlation_id: str,
    ) -> ToolInvocation:
        try:
            sess, session = await self._acquire(agent)
            result = await asyncio.wait_for(
                # The stdio analogue of HTTP's X-Correlation-ID header (see stdio_server).
                session.call_tool(tool_name, arguments, meta={"correlationId": correlation_id}),
                timeout=self.timeout,
            )
        except Exception as e:  # server spawn/protocol failure == gateway unreachable
            # A transport-level failure means this session is unusable; drop it so the next call
            # respawns instead of the client staying broken for the rest of the process.
            sess = self._sessions.get(agent)
            if sess is not None:
                self._forget(agent, sess)
            return ToolInvocation(
                tool=tool_name, ok=False, error_code=ErrorCode.UPSTREAM_UNAVAILABLE.value,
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
                code = (ErrorCode.VALIDATION_ERROR.value if "validation error" in text.lower()
                        else ErrorCode.UPSTREAM_UNAVAILABLE.value)
            return ToolInvocation(
                tool=tool_name, ok=False,
                error_code=code,
                error_message=err.get("message", text or "stdio MCP tool error"),
            )
        if isinstance(body, dict) and "data" in body:
            return ToolInvocation(tool=tool_name, ok=True, data=body["data"])
        return ToolInvocation(
            tool=tool_name, ok=False, error_code=ErrorCode.MALFORMED_UPSTREAM.value,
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
    if load_settings().gateway_transport == "stdio":
        return StdioGatewayToolClient()
    return GatewayToolClient()
