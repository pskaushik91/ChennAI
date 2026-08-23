"""WS1 (P24): a specialist drives its tools over stdio MCP end-to-end, with results
identical to the HTTP transport. Deterministic (scripted LLM double); needs the six
simulators running (`make dev-up`) because the stdio server calls them over REST.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from chennai_platform.contracts import AgentStatus  # noqa: E402

from agents._runtime.gateway import GatewayToolClient, StdioGatewayToolClient  # noqa: E402
from agents.load import load_agent_module  # noqa: E402


def _stack_up() -> bool:
    try:
        return (httpx.get("http://127.0.0.1:8101/health", timeout=2.0).status_code == 200
                and httpx.get("http://127.0.0.1:8300/health", timeout=2.0).status_code == 200)
    except httpx.HTTPError:
        return False


pytestmark = [pytest.mark.anyio, pytest.mark.skipif(not _stack_up(), reason="stack not running; run `make dev-up`.")]

nse_agent = load_agent_module("nse-stress")


def _tool_call(call_id, name, arguments):
    return SimpleNamespace(id=call_id, type="function",
                           function=SimpleNamespace(name=name, arguments=json.dumps(arguments)))


def _message(content=None, tool_calls=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls)


class _Resp:
    def __init__(self, message):
        self.choices = [SimpleNamespace(message=message)]


class ScriptedLLM:
    def __init__(self, script):
        self._script = list(script)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        if not self._script:
            return _Resp(_message(content="Grounded narrative from verified facts."))
        return _Resp(self._script.pop(0))


def _s1_script():
    return ScriptedLLM([
        _message(tool_calls=[_tool_call("c1", "credit_risk.get_nse",
                                        {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"})]),
        _message(content="I have the data."),
    ])


async def _run(gateway):
    return await nse_agent.answer(
        question="Is our Goldman Sachs stress exposure within limits?",
        history=None, llm=_s1_script(), model="scripted",
        correlation_id="stdio-agent-parity", gateway=gateway,
    )


async def test_agent_over_stdio_matches_http():
    """S1 through the agent loop over both transports → identical grounded results."""
    http_result = await _run(GatewayToolClient())
    stdio_result = await _run(StdioGatewayToolClient())

    assert stdio_result.status == AgentStatus.OK
    assert stdio_result.claims, "expected grounded claims over stdio MCP"

    def facts(result):
        return [(c.tool, c.source_system, c.text, c.value, c.unit, c.as_of_date)
                for c in result.claims]

    assert facts(stdio_result) == facts(http_result)
    assert stdio_result.warnings == http_result.warnings
    assert [c.source_system for c in stdio_result.claims] == ["madrisk-credit"] * len(stdio_result.claims)


async def test_agent_over_stdio_scope_guard_preserved():
    """An out-of-scope tool call over stdio is denied server-side; the agent reports it."""
    inv = await StdioGatewayToolClient().invoke(
        "marina.get_rwa", {}, agent="nse-stress", correlation_id="stdio-agent-scope")
    assert inv.ok is False and inv.error_code == "SCOPE_ERROR"
