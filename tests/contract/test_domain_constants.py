"""One owner per constant (refactor plan T1.3): thresholds, tool names, labels, error codes."""

from __future__ import annotations

import pytest
from chennai_platform.contracts import AgentErrorCode
from gateway_app.registry import TOOLS

from agents.domain.labels import SOURCE_LABELS, source_label
from agents.domain.persona import NARRATION_SYSTEM
from agents.domain.thresholds import bands_sentence, severity_for, utilization_flag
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


def test_bands_sentence_is_the_narration_prompts_own_wording() -> None:
    """Since T4.4 the narration prompt is rendered from it; the prompt snapshot pins the bytes."""
    assert bands_sentence() in NARRATION_SYSTEM


def test_gateway_tool_enum_equals_the_registry() -> None:
    assert {t.value for t in GatewayTool} == set(TOOLS)


def test_domain_source_matches_every_registered_tool() -> None:
    for name, spec in TOOLS.items():
        assert DOMAIN_SOURCE[name.split(".")[0]] == spec.source_system, name


def test_labels_are_todays_exact_strings() -> None:
    assert dict(SOURCE_LABELS) == {
        "madrisk-credit": "MadRisk Credit", "stress-analyzer": "Stress Analyzer", "lms": "LimMon",
        "marina": "Marina Data", "atlas-lineage": "Atlas/Lineage", "work-management": "JIRA/Confluence",
    }
    assert source_label("unknown-system") == "unknown-system"
    assert tool_source_label("limits.get_status") == "LimMon"
    assert tool_source_label("marina.get_fx_rates") == "Marina Data"
    assert tool_source_label("resolve_counterparty") == "resolve_counterparty"


def test_string_enums_keep_their_wire_values() -> None:
    assert f"{RuntimeTool.RESOLVE}" == "resolve_counterparty" and RuntimeTool.CALCULATE == "calculate"
    assert f"{KnowledgeTool.RESOLVE_ENTITY}" == "atlatica.resolve_entity"
    assert f"{AgentErrorCode.ENTITY_NOT_FOUND}" == "ENTITY_NOT_FOUND"
