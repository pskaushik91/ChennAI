"""stdio MCP transport contract tests (WS1, decision P24).

Discovery + scoping run against the spawned stdio server alone (no services needed).
Per-tool invoke round-trips and HTTP↔stdio payload parity additionally need the six
simulators (8101–8106) and the HTTP gateway (8300) running (`make dev-up`); those tests
skip cleanly when the stack is down. Deterministic; no LLM.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agents._runtime.gateway import StdioGatewayToolClient  # noqa: E402

GATEWAY_HTTP = "http://127.0.0.1:8300"
TOOL_NAME_RE = re.compile(r"^(credit_risk|stress|limits|marina|work|lineage)\.[a-z_]+$")
EXPECTED_TOOL_COUNT = 22  # Phase 4 (WS3): 15 original + 7 promoted enriched-surface tools

MANIFEST = ROOT / "data" / "seeds" / "_out" / "manifest.json"

# Valid arguments per tool (manifest-known IDs; complete-tool round-trip coverage).
TOOL_ARGS: dict[str, dict] = {
    "credit_risk.get_nse": {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"},
    "credit_risk.get_exposure_products": {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"},
    "credit_risk.list_counterparties": {},
    "credit_risk.get_utilization_overview": {"as_of_date": "2026-07-01"},
    "stress.list_scenarios": {},
    "stress.get_scenario": {"scenario_id": "SCN-2008-REPLAY", "counterparty_id": "GS_001_NYC"},
    "limits.get_status": {"counterparty_id": "DB_002_FRA"},
    "limits.get_breaches": {},
    "marina.get_capital": {},
    "marina.get_hvar": {},
    "marina.get_gsst": {},
    "marina.get_rwa": {},
    "work.get_issues": {"blocked": True},
    "work.get_releases": {},
    "lineage.get_metadata": {"term": "NSE"},
    # Phase 4 (WS3): the expanded tool surface (both transports).
    "credit_risk.get_intraday": {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"},
    "limits.get_limit_audit": {"counterparty_id": "GS_001_NYC"},
    "marina.get_desk_rwa": {"period": "2026-Q2"},
    "marina.run_query": {"metric": "rwa", "group_by": "business_line", "period": "2026-Q2"},
    "marina.get_fx_rates": {"quote_currency": "EUR", "as_of_date": "2026-07-01"},
    "work.list_documents": {},
    "work.get_document": {"doc_id": "DOC-001"},
}


def _stack_up() -> bool:
    try:
        return (httpx.get(f"{GATEWAY_HTTP}/ready", timeout=2.0).status_code == 200
                and httpx.get("http://127.0.0.1:8101/health", timeout=2.0).status_code == 200)
    except httpx.HTTPError:
        return False


STACK_UP = _stack_up()
needs_stack = pytest.mark.skipif(
    not STACK_UP, reason="services + HTTP gateway not running; run `make dev-up`."
)

client = StdioGatewayToolClient()

pytestmark = pytest.mark.anyio


# ---- discovery (no services needed) ----------------------------------------

async def test_stdio_discovery_lists_all_tools_with_compliant_descriptions():
    tools = await client.list_tools(agent=None)
    assert len(tools) == EXPECTED_TOOL_COUNT
    assert set(TOOL_ARGS) == {t["name"] for t in tools}
    for t in tools:
        assert TOOL_NAME_RE.match(t["name"]), t["name"]
        # Compliant description = positive uses + explicit exclusions (gateway standard).
        assert ("Use for" in t["description"] or "ANY cross-counterparty" in t["description"]), \
            f"{t['name']} lacks positive uses"
        assert "Do NOT use" in t["description"], f"{t['name']} lacks exclusions"
        assert t["input_schema"].get("type") == "object"


async def test_stdio_discovery_is_scoped_per_agent():
    limmon_tools = {t["name"] for t in await client.list_tools(agent="limmon")}
    # Phase 4 (WS3): lms gains its own limit-audit tool + the single cross-domain FX tool.
    assert limmon_tools == {"limits.get_status", "limits.get_breaches", "limits.get_limit_audit",
                         "marina.get_fx_rates", "lineage.get_metadata"}
    orch_tools = {t["name"] for t in await client.list_tools(agent="orchestrator")}
    assert len(orch_tools) == EXPECTED_TOOL_COUNT


async def test_stdio_scope_denied_returns_structured_error():
    inv = await client.invoke("credit_risk.get_nse", {"counterparty_id": "GS_001_NYC"},
                        agent="limmon", correlation_id="stdio-scope-test")
    assert inv.ok is False
    assert inv.error_code == "SCOPE_ERROR"
    assert "not permitted" in (inv.error_message or "")


async def test_stdio_unknown_tool_and_bad_input_errors():
    inv = await client.invoke("credit_risk.does_not_exist", {}, agent=None, correlation_id="stdio-unknown")
    assert inv.ok is False and inv.error_code == "NOT_FOUND"
    inv = await client.invoke("credit_risk.get_nse", {}, agent=None, correlation_id="stdio-bad-input")
    assert inv.ok is False and inv.error_code == "VALIDATION_ERROR"


# ---- per-tool round-trips + HTTP↔stdio parity (need the running stack) -----

@needs_stack
@pytest.mark.parametrize("tool_name", sorted(TOOL_ARGS))
async def test_stdio_invoke_round_trip_with_envelope(tool_name):
    inv = await client.invoke(tool_name, TOOL_ARGS[tool_name], agent=None,
                        correlation_id=f"stdio-rt-{tool_name}")
    assert inv.ok, f"{tool_name}: {inv.error_code} {inv.error_message}"
    data = inv.data
    for k in ("source_system", "as_of_date", "data_quality", "correlation_id"):
        assert k in data, f"{tool_name} envelope missing {k}"


@needs_stack
@pytest.mark.parametrize("tool_name", sorted(TOOL_ARGS))
async def test_http_stdio_payload_parity(tool_name):
    """Same tool, same args, same correlation ID → byte-identical data payloads (P24)."""
    cid = f"parity-{tool_name}"
    stdio_inv = await client.invoke(tool_name, TOOL_ARGS[tool_name], agent=None, correlation_id=cid)
    assert stdio_inv.ok, f"stdio {tool_name}: {stdio_inv.error_code}"
    r = httpx.post(
        f"{GATEWAY_HTTP}/tools/{tool_name}/invoke",
        json={"agent": None, "arguments": TOOL_ARGS[tool_name], "correlation_id": cid},
        timeout=15.0,
    )
    assert r.status_code == 200, f"http {tool_name}: {r.status_code}"
    http_data = r.json()["data"]
    assert json.dumps(stdio_inv.data, sort_keys=True) == json.dumps(http_data, sort_keys=True)
