"""Standard 3 — one-way dependencies, no imported entry points, no cycles, no private reach-ins.

Refactor plan T0.4 (R-22, R-23, R-24). The layers are the plan's §5 diagram, highest first:

    entry points → orchestration → domain → harness → platform

A module may import its own layer or any lower one, never a higher one. Modules outside the
diagram (simulators, knowledge, memory, gateway internals, data) are unlayered: they are still
checked for cycles and for importing an entry point.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from ._scan import (
    assert_allowlisted,
    from_imports,
    imports_of,
    module_name,
    parse,
    python_sources,
    rel,
)

SPECIALIST_DIRS = ("nse-stress", "limmon", "jira", "capital-rwa", "gsst-hvar", "release-notes",
                   "nse_stress", "capital_rwa", "gsst_hvar", "release_notes")

# The FastAPI/MCP app modules: wiring only, so nothing may import them.
ENTRY_MODULES = re.compile(
    r"^(api_app\.main|gateway_app\.main|gateway_app\.stdio_server|[a-z]+_app\.main"
    r"|knowledge\.atlatica\.retrieval\.main)$"
)

_LAYERS = ("entry", "orchestration", "domain", "harness", "platform")


def layer_of(mod: str) -> str | None:
    if ENTRY_MODULES.match(mod) or mod.startswith("scripts."):
        return "entry"
    if mod.startswith("agents.orchestrator") or mod == "api_app.chat_service":
        return "orchestration"
    head = mod.split(".")
    if mod.startswith(("agents.domain", "agents.evaluator")) or (
            len(head) > 1 and head[0] == "agents" and head[1] in SPECIALIST_DIRS):
        return "domain"
    if mod.startswith("agents._runtime"):
        return "harness"
    if mod.split(".")[0] == "chennai_platform":
        return "platform"
    return None


def _graph() -> dict[str, set[str]]:
    """First-party import graph: module -> the first-party modules it imports (any scope)."""
    files: dict[str, Path] = {module_name(p): p for p in python_sources()}
    graph: dict[str, set[str]] = {}
    for mod, path in files.items():
        targets: set[str] = set()
        # The importer's own enclosing packages are already initialised when it runs, so an edge
        # to one of them is Python's package mechanics, not a dependency (`from .gateway import`
        # inside agents._runtime does not make agents._runtime/__init__ a cycle partner).
        ancestors = {".".join(mod.split(".")[:i]) for i in range(1, mod.count(".") + 1)}
        for imp in imports_of(path):
            # `import a.b.c` executes a, a.b and a.b.c; keep each that is first-party.
            parts = imp.split(".")
            targets.update(p for p in (".".join(parts[:i]) for i in range(1, len(parts) + 1))
                           if p in files and p not in ancestors)
        targets.discard(mod)
        graph[mod] = targets
    return graph


def _module_file(mod: str) -> str:
    return next(rel(p) for p in python_sources() if module_name(p) == mod)


def upward_import_offenders() -> dict[str, str]:
    out: dict[str, str] = {}
    for mod, targets in _graph().items():
        src = layer_of(mod)
        for t in sorted(targets):
            dst = layer_of(t)
            if src and dst and _LAYERS.index(dst) < _LAYERS.index(src):
                out[f"{_module_file(mod)}::{t}"] = f"{src} imports {dst}"
    return out


def entry_import_offenders() -> dict[str, str]:
    return {
        f"{_module_file(mod)}::{t}": "imports an entry point"
        for mod, targets in _graph().items() for t in sorted(targets) if ENTRY_MODULES.match(t)
    }


def cycle_offenders() -> dict[str, str]:
    """Every strongly connected component of size > 1 (Tarjan), keyed by its sorted members."""
    graph = _graph()
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    sccs: list[list[str]] = []
    counter = [0]

    def visit(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in graph.get(v, ()):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                sccs.append(sorted(comp))

    for v in sorted(graph):
        if v not in index:
            visit(v)
    return {" <-> ".join(c): f"{len(c)} modules import each other" for c in sccs}


def _statement_modules(path: Path) -> list[tuple[int, str]]:
    """The module each import statement names (not the names it pulls out of it)."""
    out = [(line, mod) for line, mod, _ in from_imports(path)]
    out += [(n.lineno, a.name) for n in ast.walk(parse(path)) if isinstance(n, ast.Import)
            for a in n.names]
    return out


def private_import_offenders() -> dict[str, str]:
    """``from x import _name`` across modules, and any reach into ``agents._runtime`` from outside
    ``agents/``."""
    out: dict[str, str] = {}
    for path in python_sources():
        r = rel(path)
        for line, mod, name in from_imports(path):
            if name.startswith("_") and not name.startswith("__"):
                out[f"{r}::{mod}.{name}"] = f"line {line}: private name across modules"
        if not r.startswith("agents/"):
            for line, mod in _statement_modules(path):
                if mod == "agents._runtime" or mod.startswith("agents._runtime."):
                    out[f"{r}::{mod}"] = f"line {line}: outside agents/ reaches into agents._runtime"
    return out


def test_layering() -> None:
    assert_allowlisted("layering_upward", upward_import_offenders())


def test_no_entry_point_imported() -> None:
    assert_allowlisted("layering_entry_imported", entry_import_offenders())


def test_no_import_cycles() -> None:
    assert_allowlisted("layering_cycles", cycle_offenders())


def test_no_private_cross_imports() -> None:
    assert_allowlisted("no_private_cross_imports", private_import_offenders())
