"""The per-process agent runtime (refactor plan T5.2, T5.6).

- BUG-3: a capability manifest built while the gateway was down is not cached, so the next
  conversational turn lists the tools once the gateway is back.
- BUG-2: readiness probes the runtime's own gateway client rather than building a new one.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from agents.orchestrator.conversation import ManifestCache
from tests._helpers import make_runtime

pytestmark = pytest.mark.anyio

_TOOLS = [{"name": "credit_risk.get_nse", "source_system": "madrisk-credit",
           "description": "Net stress exposure. Use for NSE."}]


class _FlakyGateway:
    """Unreachable for the first ``down`` calls, then serves ``_TOOLS``."""

    def __init__(self, down: int) -> None:
        self.down = down
        self.calls = 0

    async def list_tools(self, agent):
        self.calls += 1
        if self.calls <= self.down:
            raise ConnectionError("gateway down")
        return _TOOLS


async def test_manifest_recovers_after_a_gateway_outage():
    cache, gateway = ManifestCache(), _FlakyGateway(down=1)
    first = await cache.get(gateway)
    second = await cache.get(gateway)
    assert "credit_risk.get_nse" not in first
    assert "credit_risk.get_nse" in second


async def test_manifest_with_tools_is_cached():
    cache, gateway = ManifestCache(), _FlakyGateway(down=0)
    assert await cache.get(gateway) == await cache.get(gateway)
    assert gateway.calls == 1


async def test_ready_probes_the_runtimes_own_gateway():
    gateway = _FlakyGateway(down=1)
    runtime = make_runtime(llm=SimpleNamespace(), model="m", gateway=gateway)
    assert (await runtime.ready())["gateway"] is False
    assert (await runtime.ready())["gateway"] is True
    assert gateway.calls == 2
