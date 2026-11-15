"""One owner per constant (refactor plan T1.3): thresholds, tool names, labels, error codes."""

from __future__ import annotations

import pytest
from chennai_platform.contracts import AgentErrorCode
from gateway_app.registry import TOOLS

from agents.domain.labels import SOURCE_LABELS, source_label
from agents.domain.persona import NARRATION_SYSTEM
from agents.domain.thresholds import annotate_utilization, severity_for, utilization_flag
from agents.domain.tool_names import (
    DOMAIN_SOURCE,
    GatewayTool,
    KnowledgeTool,
    RuntimeTool,
    tool_source_label,
)


@pytest.mark.parametrize("pct, flag", [
    (0.0, "OK"), (85.0, "OK"), (85.01, "WARNING"), (100.0, "WARNING"), (100.01, "BREACH"),
])
def test_utilization_flag_bounds_are_exclusive(pct: float, flag: str) -> None:
    assert utilization_flag(pct) == flag


def test_severity_is_the_worst_flag_and_none_when_empty() -> None:
    assert severity_for([]) is None
    assert severity_for([10.0, 90.0, 50.0]) == "WARNING"
    assert severity_for([90.0, 101.0]) == "BREACH"
    assert severity_for([85.0]) == "OK"


def test_rows_carry_the_code_computed_flag_instead_of_the_prompt_bands() -> None:
    """T8.2 (P76): the bands left the narration prompt; every row carries its flag instead."""
    data = {"items": [{"utilization_pct": 90.0}, {"utilization_pct": 101.0, "nested": {"utilization_pct": 3}}],
            "utilization_pct": 40, "utilization_flag": "KEEP"}
    out = annotate_utilization(data)
    assert [r["utilization_flag"] for r in out["items"]] == ["WARNING", "BREACH"]
    assert out["items"][1]["nested"]["utilization_flag"] == "OK"
    assert out["utilization_flag"] == "KEEP"            # an existing flag is never overwritten
    assert "utilization_flag" not in data["items"][0]   # the input is not mutated
    assert "85" not in NARRATION_SYSTEM and "100" not in NARRATION_SYSTEM


def test_gateway_tool_enum_equals_the_registry() -> None:
    assert {t.value for t in GatewayTool} == set(TOOLS)


def test_domain_source_matches_every_registered_tool() -> None:
    for name, spec in TOOLS.items():
        assert DOMAIN_SOURCE[name.split(".")[0]] == spec.source_system, name


def test_labels_are_the_registry_display_names() -> None:
    assert dict(SOURCE_LABELS) == {
        "madrisk-credit": "MadRisk Credit", "stress-analyzer": "Stress Analyzer", "lms": "LimMon",
        "marina": "Marina Data", "atlas-lineage": "Atlas / Lineage", "work-management": "JIRA / Confluence (Quill)",
    }
    assert source_label("unknown-system") == "unknown-system"
    assert tool_source_label("limits.get_status") == "LimMon"
    assert tool_source_label("marina.get_fx_rates") == "Marina Data"
    assert tool_source_label("resolve_counterparty") == "resolve_counterparty"


def test_string_enums_keep_their_wire_values() -> None:
    assert f"{RuntimeTool.RESOLVE}" == "resolve_counterparty" and RuntimeTool.CALCULATE == "calculate"
    assert f"{KnowledgeTool.RESOLVE_ENTITY}" == "atlatica.resolve_entity"
    assert f"{AgentErrorCode.ENTITY_NOT_FOUND}" == "ENTITY_NOT_FOUND"
