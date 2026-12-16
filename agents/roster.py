"""The specialist roster — the one definition of which agents exist (refactor plan T3.1, R-05).

Every list of agents in the repo derives from here: keyword routing, the LLM router prompt, the
capability manifest, the evaluator's roster, the API's model-selection allowlist, the generated
artifacts, and (through ``make gen``) the UI's ``roster.generated.ts``. The gateway's
``AGENT_SCOPES`` is the one exception — another component may not import this module (root rule 1)
— and a structure test asserts its keys equal :func:`model_selectable_agents`.

Three orders are kept as explicit data because each one is observable today: ``ROUTE_ORDER`` is
keyword-match precedence (and so claim order), ``PROMPT_ORDER`` is the order the router prompt, the
manifest and the evaluator roster list agents in, and ``ROSTER`` itself is display order (the UI's
Agent Canvas). Collapsing them would change routing and prompt text, so it waits for T8.2.

This module imports nothing first-party, so anything may depend on it. ``module`` is a dotted path
string, imported lazily by ``agents.load``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

ORCHESTRATOR: Final = "orchestrator"
ORCHESTRATOR_LABEL: Final = "Orchestrator"
# The grounding evaluator's wire name: not a specialist, but a node on the Agent Canvas (P80, P83).
EVALUATOR: Final = "evaluator"


@dataclass(frozen=True)
class AgentInfo:
    name: str                    # the wire token ("nse-stress") — never changes with the directory
    label: str                   # UI display name
    purpose: str                 # one line, shown to the router, the manifest and the evaluator
    keywords: tuple[str, ...]    # deterministic routing; ordered, substring-matched, lower-case
    module: str                  # importable entry point, e.g. "agents.nse_stress.agent"


# Display order (the Agent Canvas and the generated artifacts).
ROSTER: tuple[AgentInfo, ...] = (
    AgentInfo(
        name="nse-stress", label="NSE / Stress",
        purpose="counterparty NSE exposure, utilization vs limits, stress-scenario impacts",
        keywords=("nse", "net stress", "exposure", "utilization", "utilisation", "counterparty",
                  "stress scenario", "stressed", "collateral", "within limits", "2008 replay",
                  "rate shock", "300bps", "200bps"),
        module="agents.nse_stress.agent",
    ),
    AgentInfo(
        name="limmon", label="LimMon Limits",
        purpose="limit hierarchies, hard/soft limit breaches, expiries, approving authorities",
        keywords=("limit", "breach", "sub-limit", "sublimit", "hierarchy", "expiry", "over limit",
                  "approving authority", "trading limit"),
        module="agents.limmon.agent",
    ),
    AgentInfo(
        name="jira", label="JIRA",
        purpose="tickets, epics, sprints, blockers",
        keywords=("ticket", "jira", "epic", "sprint", "blocker", "blocking", "blocked", "backlog",
                  "story", "assignee"),
        module="agents.jira.agent",
    ),
    AgentInfo(
        name="capital-rwa", label="Capital & RWA",
        purpose="RWA by category/movement, capital ratios (CET1/Tier 1), Basel metrics",
        keywords=("rwa", "risk-weighted", "risk weighted", "capital", "cet1", "cet 1", "tier 1",
                  "tier1", "basel", "capital ratio", "capital adequacy"),
        module="agents.capital_rwa.agent",
    ),
    AgentInfo(
        name="gsst-hvar", label="GSST / HVAR",
        purpose="HVAR (value-at-risk) and GSST stressed P&L aggregates per portfolio",
        keywords=("hvar", "gsst", "var ", "value-at-risk", "value at risk", "market risk",
                  "stressed p&l", "stressed pnl", "historical peak"),
        module="agents.gsst_hvar.agent",
    ),
    AgentInfo(
        name="release-notes", label="Release Notes",
        purpose="release contents, changelogs, known issues",
        keywords=("release note", "release notes", "changelog", "what shipped", "what's new",
                  "whats new", "known issue", "in the release", "latest release"),
        module="agents.release_notes.agent",
    ),
)

# Keyword-match precedence: the first matching agent leads a multi-domain turn.
ROUTE_ORDER: tuple[str, ...] = (
    "limmon", "capital-rwa", "gsst-hvar", "release-notes", "jira", "nse-stress")

# The order agents are listed to a model: router prompt, capability manifest, evaluator roster.
PROMPT_ORDER: tuple[str, ...] = (
    "nse-stress", "limmon", "capital-rwa", "gsst-hvar", "jira", "release-notes")

_BY_NAME: dict[str, AgentInfo] = {a.name: a for a in ROSTER}


def specialist_names() -> tuple[str, ...]:
    """The six specialists, in display order."""
    return tuple(a.name for a in ROSTER)


def model_selectable_agents() -> frozenset[str]:
    """Every agent a request may pick a model for: the orchestrator plus the specialists."""
    return frozenset({ORCHESTRATOR, *_BY_NAME})


def info(name: str) -> AgentInfo:
    try:
        return _BY_NAME[name]
    except KeyError:
        raise ValueError(f"Unknown agent '{name}'.") from None


def in_order(order: tuple[str, ...]) -> tuple[AgentInfo, ...]:
    """``ROSTER`` re-ordered by one of the orders above."""
    return tuple(_BY_NAME[n] for n in order)


def label_of(name: str) -> str:
    return ORCHESTRATOR_LABEL if name == ORCHESTRATOR else info(name).label
