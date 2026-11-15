"""The one specialist roster (refactor plan T3.1, T3.2; P68).

Routing, prompt order and the model allowlist all derive from ``agents/roster.py``. The expected
``classify`` results below were captured from the pre-T3.1 ``orchestrator._ROUTES`` table, so a
roster edit that changes routing precedence fails here, not in production.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from scenarios import SCENARIOS

from agents import roster
from agents.load import load_agent_module, preload_all
from agents.orchestrator.orchestrator import classify

ROOT = Path(__file__).resolve().parents[2]

# Captured before T3.1 from orchestrator._ROUTES (keyword precedence = claim order).
EXPECTED_ROUTES = {
    "What is Goldman Sachs' NSE utilization, and what is its limit status?": ["limmon", "nse-stress"],
    "Why did our RWA move in 2026-Q2, and what did the GSST scenario show for the same period?":
        ["capital-rwa", "gsst-hvar"],
    "What is in the latest release, and which blockers are still open?": ["release-notes", "jira"],
    "Hello there": [],
    "Is Goldman within limits and what is its stressed exposure under the 2008 replay?":
        ["limmon", "nse-stress"],
    "Show RWA movement and CET1 ratio": ["capital-rwa"],
    "HVAR and GSST by portfolio": ["gsst-hvar"],
    "Which jira tickets are blocked in the sprint?": ["jira"],
    "What's new in the latest release?": ["release-notes"],
    "Which counterparties breach their trading limit and what is their NSE?": ["limmon", "nse-stress"],
    "market risk var for rates desk": ["gsst-hvar"],
    "capital and limits and tickets and release notes and hvar and exposure":
        ["limmon", "capital-rwa", "gsst-hvar", "release-notes", "jira", "nse-stress"],
}


@pytest.mark.parametrize("question", list(EXPECTED_ROUTES))
def test_classify_unchanged(question: str) -> None:
    assert classify(question) == EXPECTED_ROUTES[question]


def test_every_eval_scenario_is_pinned() -> None:
    assert {s.question for s in SCENARIOS.values()} <= set(EXPECTED_ROUTES)


@pytest.mark.parametrize("order", ["ROUTE_ORDER", "PROMPT_ORDER"])
def test_each_order_is_a_permutation_of_the_roster(order: str) -> None:
    names = getattr(roster, order)
    assert sorted(names) == sorted(roster.specialist_names()) and len(set(names)) == len(names)


def test_gateway_scopes_equal_the_model_selectable_agents() -> None:
    """The gateway may not import agents/ (root rule 1), so this pins its AGENT_SCOPES keys."""
    tree = ast.parse((ROOT / "mcp/shared-gateway/gateway_app/registry.py").read_text())
    keys = next({k.value for k in n.value.keys} for n in tree.body
                if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") == "AGENT_SCOPES")
    assert keys == roster.model_selectable_agents()


def test_unknown_agent_is_a_value_error() -> None:
    with pytest.raises(ValueError, match="Unknown agent 'nope'"):
        roster.info("nope")
    with pytest.raises(ValueError):
        load_agent_module("nope")


@pytest.mark.parametrize("name", roster.specialist_names())
def test_every_roster_module_imports_and_builds_a_spec(name: str) -> None:
    """T3.2: each specialist is a plain package imported by its roster module path."""
    module = load_agent_module(name)
    assert module.__name__ == roster.info(name).module
    assert module.build_spec().name == name


def test_preload_all_is_best_effort() -> None:
    preload_all()  # never raises
