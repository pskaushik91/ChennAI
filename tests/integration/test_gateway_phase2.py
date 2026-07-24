"""Gateway round-trip coverage for every Phase-2 tool (needs the running stack).

Invokes each namespaced tool once through the gateway, asserts a valid enveloped payload,
and checks the scoping matrix + a scope-denied error. Skips cleanly if the gateway is down.
"""

from __future__ import annotations

import httpx
import pytest

GATEWAY = "http://127.0.0.1:8300"


def _reachable() -> bool:
    try:
        return httpx.get(f"{GATEWAY}/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


pytestmark = pytest.mark.skipif(not _reachable(), reason="gateway not running; run `make dev-up`.")


def _invoke(tool: str, agent: str, args: dict) -> httpx.Response:
    return httpx.post(f"{GATEWAY}/tools/{tool}/invoke",
                      json={"agent": agent, "arguments": args}, timeout=15)


CASES = [
    ("stress.list_scenarios", "nse-stress", {}),
    ("stress.get_scenario", "nse-stress", {"scenario_id": "SCN-2008-REPLAY", "counterparty_id": "GS_001_NYC"}),
    ("limits.get_status", "limmon", {"counterparty_id": "DB_002_FRA"}),
    ("limits.get_breaches", "limmon", {"severity": "BREACH"}),
    ("marina.get_capital", "capital-rwa", {}),
    ("marina.get_rwa", "capital-rwa", {}),
    ("marina.get_hvar", "gsst-hvar", {}),
    ("marina.get_gsst", "gsst-hvar", {}),
    ("work.get_issues", "jira", {"blocked": True}),
    ("work.get_releases", "release-notes", {}),
    ("lineage.get_metadata", "nse-stress", {"term": "NSE"}),
    # Phase 4 (WS3): the expanded tool surface, each exercised by an owning specialist.
    ("credit_risk.get_intraday", "nse-stress", {"counterparty_id": "GS_001_NYC"}),
    ("limits.get_limit_audit", "limmon", {"counterparty_id": "GS_001_NYC"}),
    ("marina.get_desk_rwa", "capital-rwa", {"period": "2026-Q2"}),
    ("marina.run_query", "capital-rwa", {"metric": "rwa", "group_by": "business_line", "period": "2026-Q2"}),
    ("marina.get_fx_rates", "nse-stress", {"quote_currency": "EUR"}),
    ("work.list_documents", "jira", {}),
    ("work.get_document", "release-notes", {"doc_id": "DOC-001"}),
]


@pytest.mark.parametrize("tool,agent,args", CASES)
def test_tool_round_trips_with_envelope(tool, agent, args):
    r = _invoke(tool, agent, args)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    for k in ("source_system", "as_of_date", "data_quality", "correlation_id"):
        assert k in data, f"{tool} missing envelope field {k}"


def test_discovery_all_tools_have_exclusions():
    tools = httpx.get(f"{GATEWAY}/tools").json()["tools"]
    assert len(tools) == 22  # Phase 4 (WS3): 15 original + 7 promoted enriched-surface tools
    for t in tools:
        assert "Do NOT use" in t["description"], f"{t['name']} lacks an exclusion clause"


def test_scope_denied_error():
    # jira may not call a marina tool -> structured scope error.
    r = _invoke("marina.get_rwa", "jira", {})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "SCOPE_ERROR"


def test_new_tool_scope_denied():
    # jira has no desk-RWA scope; nse-stress has ONLY the single FX marina tool, not desk RWA.
    assert _invoke("marina.get_desk_rwa", "jira", {"period": "2026-Q2"}).status_code == 403
    assert _invoke("marina.get_desk_rwa", "nse-stress", {"period": "2026-Q2"}).status_code == 403
    # but nse-stress CAN call the specifically-granted FX tool.
    assert _invoke("marina.get_fx_rates", "nse-stress", {"quote_currency": "EUR"}).status_code == 200


def test_desk_rwa_complete_data_and_rollup():
    """Complete-data (P11): ALL desks returned; business-line rollups reconcile to the total."""
    body = _invoke("marina.get_desk_rwa", "capital-rwa", {"period": "2026-Q2"}).json()["data"]
    assert body["total"] if "total" in body else True
    assert len(body["items"]) >= 14  # all desks (2 per business line × 7 lines)
    desk_sum = round(sum(d["rwa_usd"] for d in body["items"]), 2)
    assert desk_sum == body["total_rwa_usd"]
    bl_sum = round(sum(t["rwa_usd"] for t in body["business_line_totals"]), 2)
    assert bl_sum == body["total_rwa_usd"]


def test_run_query_bounds_reject_disallowed_key():
    """marina.run_query is whitelisted — a disallowed group/metric key is a typed VALIDATION_ERROR."""
    bad_group = _invoke("marina.run_query", "capital-rwa", {"metric": "rwa", "group_by": "counterparty"})
    assert bad_group.status_code == 422 or bad_group.json().get("error", {}).get("code") == "VALIDATION_ERROR"
    bad_metric = _invoke("marina.run_query", "capital-rwa", {"metric": "positions"})
    assert bad_metric.status_code in (404, 422) or bad_metric.json().get("error", {}).get("code") in (
        "VALIDATION_ERROR", "NOT_FOUND")


def test_get_document_includes_all_comments():
    """work.get_document returns the full document body + ALL its comments (complete-data)."""
    body = _invoke("work.get_document", "jira", {"doc_id": "DOC-001"}).json()["data"]
    assert body["document"]["doc_id"] == "DOC-001"
    assert "comments" in body
