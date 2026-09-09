"""The compact agent/tool roster the evaluator is shown (P60).

Replaces `catalogue.py`, which rendered all 28 tool descriptions plus every agent's full scope —
4.5k characters that bought exactly one check (`tool_appropriateness`) and cost most of the 25s
latency. Names alone still let the model notice the failure that matters here: a question about
limit breaches answered without ever consulting `limmon`.

Built once at API start-up. Everything comes from inside `agents/` — never `gateway_app.registry`,
which is another component's internal module (root rule 1).
"""

from __future__ import annotations

from chennai_platform.observability import get_logger

logger = get_logger("evaluator")


def build_roster() -> dict:
    """`{agent: purpose}` plus the flat set of tool names each agent holds. Never raises."""
    from agents.load import load_agent_module
    from agents.orchestrator.orchestrator import _AGENT_PURPOSE

    scopes: dict[str, list[str]] = {}
    for agent in _AGENT_PURPOSE:
        try:
            scopes[agent] = sorted(load_agent_module(agent).build_spec().gateway_tool_names)
        except Exception as e:  # a roster is advisory; never break start-up over it
            logger.info("roster: spec unavailable agent=%s err=%s", agent, type(e).__name__)
            scopes[agent] = []
    return {"agents": dict(_AGENT_PURPOSE), "scopes": scopes}


def render(roster: dict | None) -> str:
    """Roster as prompt text — one line per agent, tool names only, no descriptions."""
    if not roster:
        return "(The agent roster is unavailable this turn — judge on the ledger alone.)"
    lines = [
        f"- {name}: {purpose} [{', '.join(roster['scopes'].get(name) or ['-'])}]"
        for name, purpose in roster.get("agents", {}).items()
    ]
    return "SPECIALISTS AVAILABLE (name: what it covers [its tools]):\n" + "\n".join(lines)
