"""The runtime records what it actually called (P58), with the arguments it passed.

Before this, tool arguments existed nowhere: `ToolInvocation` held name+outcome, the `invocations`
list was local to `run_agent` and discarded, and three call sites recorded nothing at all — a
successful entity resolution, every `calculate` in the narration sub-loop, and the orchestrator's
Atlatica lookups. Each test below pins one of those gaps closed, because each is a step a user
would otherwise see no evidence of.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from agents._runtime.gateway import ToolInvocation  # noqa: E402
from agents._runtime.guard import ToolFirstGuard  # noqa: E402
from agents._runtime.ledger import records_for  # noqa: E402
from agents._runtime.loop import _execute_tool_call  # noqa: E402

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


class _Spec:
    name = "nse-stress"
    gateway_tool_names = ["credit_risk.get_nse"]


class _Gateway:
    """Records what it was asked for and returns a fixed outcome."""

    def __init__(self, ok: bool = True):
        self.ok, self.seen = ok, []

    async def invoke(self, tool, arguments, caller, correlation_id):
        self.seen.append((tool, arguments, caller))
        if self.ok:
            return ToolInvocation(tool=tool, ok=True, data={"rows": [{"usd": 1.0}]})
        return ToolInvocation(tool=tool, ok=False, error_code="UPSTREAM_UNAVAILABLE")


class _Resolver:
    def __init__(self, found: bool = True):
        self.found = found

    def resolve(self, name):
        if self.found:
            return type("R", (), {"status": "resolved", "counterparty_id": "CP-0001",
                                  "candidates": []})()
        return type("R", (), {"status": "not_found", "counterparty_id": None, "candidates": []})()

    def display_name(self, cid):
        return "Zenith Capital (demo)"


async def _run(name, args, gateway, resolver):
    invocations: list[ToolInvocation] = []
    await _execute_tool_call(name, args, _Spec(), gateway, resolver, ToolFirstGuard(),
                             invocations, "cid-1", {})
    return invocations


async def test_gateway_call_records_its_arguments_and_duration():
    inv = await _run("credit_risk.get_nse", {"counterparty_id": "CP-0001", "as_of_date": "2026-03-31"},
                     _Gateway(), _Resolver())
    assert len(inv) == 1
    assert inv[0].arguments == {"counterparty_id": "CP-0001", "as_of_date": "2026-03-31"}
    assert inv[0].ok is True
    assert inv[0].duration_ms is not None and inv[0].duration_ms >= 0


async def test_a_failed_gateway_call_is_recorded_with_its_error_code():
    inv = await _run("credit_risk.get_nse", {"counterparty_id": "CP-9"}, _Gateway(ok=False),
                     _Resolver())
    assert inv[0].ok is False and inv[0].error_code == "UPSTREAM_UNAVAILABLE"
    assert inv[0].arguments == {"counterparty_id": "CP-9"}


async def test_a_SUCCESSFUL_entity_resolution_is_recorded():
    """It grounds no claim, so it never reaches `tools_used` — but it is exactly the step a user
    wants to see: proof the name they typed was matched before anything was fetched."""
    inv = await _run("resolve_counterparty", {"name": "Zenith"}, _Gateway(), _Resolver())
    assert len(inv) == 1
    assert inv[0].tool == "resolve_counterparty" and inv[0].ok is True
    assert inv[0].arguments == {"name": "Zenith"}


async def test_a_failed_entity_resolution_is_still_recorded():
    inv = await _run("resolve_counterparty", {"name": "Nope"}, _Gateway(), _Resolver(found=False))
    assert inv[0].ok is False and inv[0].error_code == "ENTITY_NOT_FOUND"
    assert inv[0].arguments == {"name": "Nope"}


async def test_calls_are_recorded_in_order_with_agent_attribution():
    invocations: list[ToolInvocation] = []
    gw, rs = _Gateway(), _Resolver()
    for name, args in (("resolve_counterparty", {"name": "Zenith"}),
                       ("credit_risk.get_nse", {"counterparty_id": "CP-0001"})):
        await _execute_tool_call(name, args, _Spec(), gw, rs, ToolFirstGuard(), invocations,
                                 "cid-1", {})
    records = records_for("nse-stress", invocations)
    assert [r.tool for r in records] == ["resolve_counterparty", "credit_risk.get_nse"]
    assert {r.agent for r in records} == {"nse-stress"}
    assert [r.kind for r in records] == ["runtime", "gateway"]


async def test_narration_records_each_calculate_call():
    """The aggregate an answer quotes is computed in the narration sub-loop, which recorded
    nothing at all before P58."""
    from types import SimpleNamespace

    from agents._runtime.loop import _narrate

    class _CalcLLM:
        def __init__(self):
            self.n = 0
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

        async def _create(self, **kwargs):
            self.n += 1
            if self.n == 1:
                tc = SimpleNamespace(
                    id="t1", type="function",
                    function=SimpleNamespace(name="calculate",
                                             arguments='{"expression": "sum(rows.usd)"}'))
                return SimpleNamespace(choices=[SimpleNamespace(
                    message=SimpleNamespace(content="", tool_calls=[tc]))])
            return SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content="Total is $1.", tool_calls=None))])

    spec = SimpleNamespace(narration_system="s")
    invocations: list[ToolInvocation] = []
    text = await _narrate(_CalcLLM(), "m", spec, "total?", {"rows": [{"usd": 1.0}]},
                          None, None, None, invocations)
    assert text == "Total is $1."
    assert [i.tool for i in invocations] == ["calculate"]
    assert invocations[0].arguments == {"expression": "sum(rows.usd)"}
