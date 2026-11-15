"""The evaluation scenario table — data, not code (P52).

One definition, consumed by both tiers: the deterministic suite in this directory and the live
runner in ``scripts/eval_live.py``. Keeping it in one place is the point — the drift between
``tests/CLAUDE.md``'s described coverage and the code's actual coverage is what motivated this
suite in the first place.

Scope is the three **cross-domain** scenarios. ``docs/scenarios.md`` has defined S7–S9 since Phase
2 and the seed generator emits a manifest entry for each, but nothing consumed them, while
``agents/CLAUDE.md`` claimed "orchestrator end-to-end tests (S7–S9 cross-domain traceability)".
Single-domain live coverage stays in ``scripts/live_smoke.py`` (``make gate``), untouched.

Expected values come from the seed manifest wherever the manifest states them
(``tests/CLAUDE.md``: never assert against a figure hard-coded in a test).
``test_scenarios_agree_with_manifest`` guards the fields the manifest does not carry.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "data" / "seeds" / "_out" / "manifest.json"


@dataclass(frozen=True)
class Scenario:
    """One cross-domain evaluation case."""

    id: str
    question: str
    expected_agents: tuple[str, ...]
    expected_tools: tuple[str, ...]
    expected_source_systems: tuple[str, ...]
    description: str


# Questions are worded to hit exactly the intended specialists through the deterministic keyword
# table (`agents.roster` keywords) — e.g. S8 deliberately avoids "stressed", which is an nse-stress
# keyword and would pull a third, irrelevant specialist into a capital/market-risk question.
SCENARIOS: dict[str, Scenario] = {
    "S7": Scenario(
        id="S7",
        # Names the entity by ALIAS, not display name. Per D10 the seeds are fictional entities
        # whose aliases are the familiar business names, and the resolver resolves the alias:
        # "Goldman Sachs" → GS_001_NYC, while "Golden State Securities" (the display name) is
        # NOT_FOUND. `scripts/live_smoke.py` words its S1 turn the same way.
        question="What is Goldman Sachs' NSE utilization, and what is its limit status?",
        expected_agents=("nse-stress", "limmon"),
        expected_tools=("credit_risk.get_nse", "limits.get_status"),
        expected_source_systems=("madrisk-credit", "lms"),
        description="NSE warning + limit status for the same counterparty (madrisk + LimMon).",
    ),
    "S8": Scenario(
        id="S8",
        question=(
            "Why did our RWA move in 2026-Q2, and what did the GSST scenario show for the same "
            "period?"
        ),
        expected_agents=("capital-rwa", "gsst-hvar"),
        expected_tools=("marina.get_rwa", "marina.get_gsst"),
        expected_source_systems=("marina",),
        description="RWA movement + rate-shock GSST for the same period.",
    ),
    "S9": Scenario(
        id="S9",
        question="What is in the latest release, and which blockers are still open?",
        expected_agents=("release-notes", "jira"),
        expected_tools=("work.get_releases", "work.get_issues"),
        expected_source_systems=("work-management",),
        description="Latest release contents + open blockers (Release Notes + JIRA).",
    ),
}


def manifest() -> dict[str, Any]:
    """The seed expectations manifest. Raises if seeds have not been generated."""
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"{MANIFEST_PATH} missing; run `make seeds`.")
    return json.loads(MANIFEST_PATH.read_text())


def manifest_available() -> bool:
    return MANIFEST_PATH.exists()


def manifest_entry(scenario_id: str) -> dict[str, Any]:
    return manifest()["scenarios"][scenario_id]


def manifest_source_systems(scenario_id: str) -> Optional[list[str]]:
    """The manifest's own ``source_systems`` for a scenario, when it declares them.

    S7 and S8 carry it; S9 does not. The scenario table fills that gap and
    ``test_scenarios_agree_with_manifest`` asserts the two never diverge where both speak.
    """
    expected = manifest_entry(scenario_id).get("expected", {})
    systems = expected.get("source_systems")
    return list(systems) if systems else None
