"""A failed tool is attributed to the system that serves it (refactor plan T4.6, BUG-5).

Before T4.6 every specialist named its own fixed source label whatever failed: nse-stress said
"(source: MadRisk Credit)" for a failed ``stress.get_scenario``, and limmon said "LimMon" for a
failed ``marina.get_fx_rates``. nse-stress also lacked P53's resolution-specific wording. The
unchanged cases are pinned too: a failure in the agent's own system keeps today's exact sentence.
"""

from __future__ import annotations

import pytest
from chennai_platform.contracts import AgentErrorCode, AgentStatus

from agents._runtime import ToolFirstGuard, ToolInvocation
from agents.load import load_agent_module


def _limitation(agent: str, tool: str, code: str = "NOT_FOUND", message: str | None = None) -> str:
    spec = load_agent_module(agent).build_spec()
    from agents._runtime.results import build_standard_result

    builder = spec.result_builder or build_standard_result
    inv = ToolInvocation(tool=tool, ok=False, error_code=code, error_message=message)
    built = builder(ToolFirstGuard(), [inv], spec)
    assert built.status == AgentStatus.FAILED and len(built.limitations) == 1
    return built.limitations[0]


@pytest.mark.parametrize(("agent", "tool", "label"), [
    ("nse-stress", "stress.get_scenario", "Stress Analyzer"),     # BUG-5: was MadRisk Credit
    ("nse-stress", "marina.get_fx_rates", "Marina Data"),         # BUG-5: was MadRisk Credit
    ("limmon", "marina.get_fx_rates", "Marina Data"),             # BUG-5: was LimMon
    ("gsst-hvar", "stress.get_scenario", "Stress Analyzer"),      # BUG-5: was Marina Data
    *((a, "lineage.get_metadata", "Atlas / Lineage")                # BUG-5: was each agent's own
      for a in ("nse-stress", "limmon", "jira", "capital-rwa", "gsst-hvar", "release-notes")),
])
def test_a_cross_system_failure_names_its_real_source(agent: str, tool: str, label: str) -> None:
    assert f"I couldn't pull that from {tool} (source: {label}) — NOT_FOUND." in _limitation(agent, tool)


@pytest.mark.parametrize(("agent", "tool", "label"), [
    ("nse-stress", "credit_risk.get_nse", "MadRisk Credit"),
    ("limmon", "limits.get_status", "LimMon"),
    ("capital-rwa", "marina.get_rwa", "Marina Data"),
    ("gsst-hvar", "marina.get_hvar", "Marina Data"),
    ("jira", "work.get_issues", "JIRA / Confluence (Quill)"),
    ("release-notes", "work.get_releases", "JIRA / Confluence (Quill)"),
])
def test_an_own_system_failure_keeps_todays_sentence(agent: str, tool: str, label: str) -> None:
    nudge = load_agent_module(agent).build_spec().nudge
    assert _limitation(agent, tool) == f"I couldn't pull that from {tool} (source: {label}) — NOT_FOUND. {nudge}"


def test_nse_stress_failed_resolution_uses_the_p53_wording() -> None:
    text = _limitation("nse-stress", "resolve_counterparty", AgentErrorCode.ENTITY_NOT_FOUND, "Widgets Inc")
    assert text.startswith("I couldn't identify a counterparty matching “Widgets Inc”, so I have no "
                           "MadRisk Credit data to report for it.")
