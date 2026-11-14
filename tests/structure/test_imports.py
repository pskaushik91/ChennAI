"""One way onto the import path: ``pytest.ini`` and ``PYTHONPATH``, never ``sys.path`` edits.

Refactor plan T0.3 (R-18). ``scripts/gen_artifacts.py`` is the single allowed exception: its
``_import_from`` inserts a component directory for one import and removes it again.
"""

from __future__ import annotations

import ast

from ._scan import parse, python_sources, rel

ALLOWED = {"scripts/gen_artifacts.py"}
_MUTATORS = {"insert", "append", "extend", "remove"}


def _mutates_sys_path(node: ast.AST) -> bool:
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr in _MUTATORS):
        return False
    target = node.func.value
    return (isinstance(target, ast.Attribute) and target.attr == "path"
            and isinstance(target.value, ast.Name) and target.value.id == "sys")


def test_no_sys_path_mutation() -> None:
    found = {
        rel(p): sorted(n.lineno for n in ast.walk(parse(p)) if _mutates_sys_path(n))
        for p in python_sources(include_tests=True) if rel(p) not in ALLOWED
    }
    offenders = {k: v for k, v in found.items() if v}
    assert not offenders, f"sys.path is mutated outside pytest.ini/PYTHONPATH: {offenders}"
