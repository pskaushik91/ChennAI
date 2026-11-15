"""The compact agent/tool roster the evaluator is shown (P60).

Replaces `catalogue.py`, which rendered all 28 tool descriptions plus every agent's full scope —
4.5k characters that bought exactly one check (`tool_appropriateness`) and cost most of the 25s
latency. Names alone still let the model notice the failure that matters here: a question about
limit breaches answered without ever consulting `limmon`.

Built once at API start-up. Everything comes from inside `agents/` — `agents.roster` (T3.1) and each
`build_spec()` — never `gateway_app.registry`, which is another component's internal module (root
rule 1). Before T3.1 this imported the orchestrator, which imports the evaluator: a cycle (R-22).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from chennai_platform.observability import get_logger

from agents import roster
from agents.load import load_agent_module

logger = get_logger("evaluator")


@dataclass(frozen=True)
class Roster:
    """``{agent: purpose}`` plus the tool names each agent holds (T4.7: replaces the loose dict)."""

    purposes: Mapping[str, str]
    scopes: Mapping[str, tuple[str, ...]]


def build_roster() -> Roster:
    """Every specialist, in prompt order, with its tool names. Never raises."""
    agents = roster.in_order(roster.PROMPT_ORDER)
    scopes: dict[str, tuple[str, ...]] = {}
    for agent in (a.name for a in agents):
        try:
            scopes[agent] = tuple(sorted(load_agent_module(agent).build_spec().gateway_tool_names))
        except Exception as e:  # a roster is advisory; never break start-up over it
            logger.info("roster: spec unavailable agent=%s err=%s", agent, type(e).__name__)
            scopes[agent] = ()
    return Roster(purposes={a.name: a.purpose for a in agents}, scopes=scopes)


def render(r: Roster | None) -> str:
    """Roster as prompt text — one line per agent, tool names only, no descriptions."""
    if r is None or not r.purposes:
        return "(The agent roster is unavailable this turn — judge on the ledger alone.)"
    lines = [
        f"- {name}: {purpose} [{', '.join(r.scopes.get(name) or ['-'])}]"
        for name, purpose in r.purposes.items()
    ]
    return "SPECIALISTS AVAILABLE (name: what it covers [its tools]):\n" + "\n".join(lines)
