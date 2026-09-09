"""The grounding evaluator (P58, narrowed by P60) — advisory, display-only, fail-soft.

Not a specialist: no MCP scope, no ``AGENT_SCOPES`` entry, calls no tools. Code computes every
falsifiable check (`checks.py`); an independent model on a second provider answers the one question
code cannot — whether the tool arguments reflect what the user asked.
"""

from .checks import code_checks
from .evaluator import (
    EVALUATOR_TIMEOUT_SECONDS,
    MAX_PROMPT_CHARS,
    evaluate_grounding,
    not_applicable_verdict,
)
from .roster import build_roster, render

__all__ = [
    "EVALUATOR_TIMEOUT_SECONDS",
    "MAX_PROMPT_CHARS",
    "build_roster",
    "code_checks",
    "evaluate_grounding",
    "not_applicable_verdict",
    "render",
]
