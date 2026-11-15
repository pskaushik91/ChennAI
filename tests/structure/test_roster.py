"""Standard 1 — the specialist roster is defined once (refactor plan T0.4; R-05).

A "roster literal" is any collection literal naming four or more of the six specialists — as
direct elements, dict keys, or the first element of tuple elements (the shape of ``_ROUTES``).
The only home allowed for one is ``agents/roster.py`` (created by T3.1).
"""

from __future__ import annotations

import ast
import re

from agents.roster import ORCHESTRATOR, specialist_names  # imports nothing first-party (T3.1)

from ._scan import ROOT, assert_allowlisted, parse, python_sources, rel, text_sources

SPECIALISTS = frozenset(specialist_names())
ROSTER_HOME = "agents/roster.py"
# The gateway's scope table is keyed by agent and may not import agents/ (root rule 1, P68). It is
# exempt here and pinned instead by test_gateway_scopes_cover_exactly_the_roster below.
GATEWAY_SCOPES = "mcp/shared-gateway/gateway_app/registry.py"
_THRESHOLD = 4
_TS_EXEMPT = ("architecture.ts", "techstack.ts", "grounding.ts")


def _names_in(node: ast.AST) -> set[str]:
    if isinstance(node, ast.Dict):
        elts = [k for k in node.keys if k is not None]
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        elts = list(node.elts)
    else:
        return set()
    found: set[str] = set()
    for e in elts:
        if isinstance(e, ast.Tuple) and e.elts:
            e = e.elts[0]
        if isinstance(e, ast.Constant) and e.value in SPECIALISTS:
            found.add(e.value)
    return found


def roster_literal_offenders() -> dict[str, str]:
    out: dict[str, str] = {}
    for path in python_sources():
        r = rel(path)
        if r in (ROSTER_HOME, GATEWAY_SCOPES):
            continue
        lines = sorted(n.lineno for n in ast.walk(parse(path)) if len(_names_in(n)) >= _THRESHOLD)
        if lines:
            out[r] = f"roster literal at lines {lines}"
    quoted = re.compile(r"""["'](%s)["']""" % "|".join(map(re.escape, sorted(SPECIALISTS))))
    for path in text_sources(".ts", ".tsx"):
        r = rel(path)
        if r.endswith((".generated.ts", *_TS_EXEMPT)) or ".test." in r or "/e2e/" in r:
            continue
        if len(set(quoted.findall(path.read_text(encoding="utf-8")))) >= _THRESHOLD:
            out[r] = "names the specialist roster"
    return out


def _registry_scope_keys() -> set[str]:
    tree = parse(ROOT / "mcp/shared-gateway/gateway_app/registry.py")
    for node in tree.body:
        target = getattr(node, "target", None) or (getattr(node, "targets", None) or [None])[0]
        if isinstance(target, ast.Name) and target.id == "AGENT_SCOPES":
            assert isinstance(node.value, ast.Dict)
            return {k.value for k in node.value.keys if isinstance(k, ast.Constant)}
    raise AssertionError("AGENT_SCOPES not found in gateway_app/registry.py")


def test_roster_single_source() -> None:
    assert_allowlisted("roster_single_source", roster_literal_offenders())


def test_gateway_scopes_cover_exactly_the_roster() -> None:
    assert _registry_scope_keys() == SPECIALISTS | {ORCHESTRATOR}
