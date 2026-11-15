"""The grounding evaluator (P58, narrowed by P60) — advisory, display-only, fail-soft.

Not a specialist: no MCP scope, no ``AGENT_SCOPES`` entry, calls no tools. Code computes every
falsifiable check (`checks.py`); an independent model on a second provider answers the one question
code cannot — whether the tool arguments reflect what the user asked.
"""

from .checks import code_checks
from .evaluator import (
    MAX_PROMPT_CHARS,
    EvaluatorDeps,
    evaluate_grounding,
    not_applicable_verdict,
    system_prompt,
)
from .roster import Roster, build_roster, render

__all__ = [
    "EvaluatorDeps",
    "MAX_PROMPT_CHARS",
    "Roster",
    "build_roster",
    "code_checks",
    "evaluate_grounding",
    "not_applicable_verdict",
    "render",
    "system_prompt",
]
