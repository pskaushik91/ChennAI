"""Both gateway transports give the agent layer the same ``ToolInvocation`` (refactor plan T4.5).

Review focus 3: the deterministic suites mostly drive HTTP while the running stack uses stdio, so a
divergence between them would go unseen. The error cases need no upstream service — the HTTP client
is pointed at the gateway app in-process and the stdio client spawns its own server — so they run
with the stack down. Only the successful call needs madrisk-credit.

Review focus 2: stdio sessions, futures and locks bind to the event loop that made them, and the
suite runs one loop per test. A client built in one loop must keep working in the next, and leave
no child process behind.
"""

from __future__ import annotations

import asyncio
import subprocess
import time
from dataclasses import asdict

import httpx
import pytest
from gateway_app.main import app as gateway_app

from agents._runtime.gateway import GatewayToolClient, StdioGatewayToolClient
from agents._runtime.gateway import http as http_transport


@pytest.fixture
def in_process_http(monkeypatch) -> GatewayToolClient:
    """The HTTP client, talking to the gateway app through ASGI instead of port 8300."""
    def client(timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=gateway_app), timeout=timeout)

    monkeypatch.setattr(http_transport, "async_client", client)
    return GatewayToolClient(base_url="http://gateway")


def _comparable(inv, *, message: bool = True) -> dict:
    out = asdict(inv)
    out.pop("duration_ms")
    if not message:
        out.pop("error_message")
    return out


def _madrisk_up() -> bool:
    try:
        return httpx.get("http://127.0.0.1:8101/health", timeout=1).status_code == 200
    except httpx.HTTPError:
        return False


CASES = [
    # (id, tool, arguments, agent, expected code, compare message?)
    ("not_found", "credit_risk.no_such_tool", {}, None, "NOT_FOUND", True),
    ("scope", "credit_risk.get_nse", {"counterparty_id": "GS_001_NYC"}, "jira", "SCOPE_ERROR", True),
    # The MCP SDK validates arguments against the input schema BEFORE the gateway's handler runs,
    # with its own wording; the code is the same, the message is the SDK's.
    ("validation", "credit_risk.get_nse", {}, "nse-stress", "VALIDATION_ERROR", False),
]


@pytest.mark.parametrize(("case", "tool", "args", "agent", "code", "message"), CASES,
                         ids=[c[0] for c in CASES])
def test_error_invocations_match_across_transports(in_process_http, case, tool, args, agent,  # noqa: PLR0913
                                                   code, message) -> None:
    async def both():
        stdio = StdioGatewayToolClient()
        try:
            return (await in_process_http.invoke(tool, args, agent, f"parity-{case}"),
                    await stdio.invoke(tool, args, agent, f"parity-{case}"))
        finally:
            await stdio.aclose()

    via_http, via_stdio = asyncio.run(both())
    assert via_http.error_code == code and via_stdio.error_code == code
    assert _comparable(via_http, message=message) == _comparable(via_stdio, message=message)


@pytest.mark.skipif(not _madrisk_up(), reason="madrisk-credit not running; run `make dev-up`.")
def test_success_invocations_match_across_transports(in_process_http) -> None:
    async def both():
        stdio = StdioGatewayToolClient()
        try:
            args = {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"}
            return (await in_process_http.invoke("credit_risk.get_nse", args, "nse-stress", "parity-ok"),
                    await stdio.invoke("credit_risk.get_nse", args, "nse-stress", "parity-ok"))
        finally:
            await stdio.aclose()

    via_http, via_stdio = asyncio.run(both())
    assert via_http.ok and via_stdio.ok
    assert _comparable(via_http) == _comparable(via_stdio)


def _stdio_children() -> set[str]:
    out = subprocess.run(["pgrep", "-f", "gateway_app.stdio_server"], capture_output=True, text=True)
    return set(out.stdout.split())


def test_stdio_client_survives_a_new_event_loop() -> None:
    before = _stdio_children()
    client = StdioGatewayToolClient()

    async def call():
        return await client.invoke("credit_risk.no_such_tool", {}, None, "loop-test")

    first = asyncio.run(call())    # loop 1 spawns a session...
    second = asyncio.run(call())   # ...loop 2 must not reuse it, and must work
    asyncio.run(client.aclose())
    assert first.error_code == second.error_code == "NOT_FOUND"

    deadline = time.monotonic() + 10
    while _stdio_children() - before and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not (_stdio_children() - before), "a stdio gateway child outlived its event loop"
