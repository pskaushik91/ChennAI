"""stdio transport: a real MCP client holding one persistent session per agent identity (P24, P47)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import sys
from typing import Any

from chennai_platform.contracts import ErrorCode
from chennai_platform.shared.settings import REPO_ROOT, load_settings
from mcp.client.stdio import stdio_client

from mcp import ClientSession, StdioServerParameters

from .types import ToolDescriptor, ToolInvocation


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
        self._root = REPO_ROOT
        self._gateway_dir = self._root / "mcp" / "shared-gateway"
        # Never module-level: sessions, futures, locks and tasks all bind to the event loop that
        # created them (the trap documented at orchestrator.py for MAX_CONCURRENT_SPECIALISTS).
        self._sessions: dict[str | None, _StdioSession] = {}
        self._locks: dict[str | None, asyncio.Lock] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def _server_params(self, agent: str | None):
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

    async def list_tools(self, agent: str | None = None) -> list[ToolDescriptor]:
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
        body = _json_object(text)
        if result.isError:
            err = body.get("error", {}) if isinstance(body.get("error"), dict) else {}
            code = err.get("code") or _sdk_error_code(text)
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


def _json_object(text: str) -> dict:
    """The tool result's JSON object; ``{}`` for anything else. The server sends bare JSON (T4.5)."""
    try:
        body = json.loads(text) if text else {}
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _sdk_error_code(text: str) -> str:
    """The code for an error the MCP SDK raised itself, before the gateway's handler ran.

    The SDK pre-validates arguments against the declared input schema and rejects with its own
    prose ("Input validation error: …") — the same meaning as the gateway's own input validation.
    Anything else the SDK reports (a crash inside the server) is the gateway being unavailable.
    """
    return (ErrorCode.VALIDATION_ERROR.value if "validation error" in text.lower()
            else ErrorCode.UPSTREAM_UNAVAILABLE.value)
