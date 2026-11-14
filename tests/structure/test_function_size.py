"""Standard 4 — no function too long or too wide to summarise in one line (refactor plan T0.4; R-31).

Limits: 60 lines (``def`` line to last line, decorators excluded) and 6 parameters (``self``/``cls``
excluded; ``*args``/``**kwargs`` count). Exempt: ``data/seeds/`` (deterministic generators whose
byte-identical output is their contract) and FastAPI route handlers, whose parameters ARE the
query surface. ``create_app`` is not exempt in code — its entries sit in the allowlist until
T2.3 / T6.1 remove them.
"""

from __future__ import annotations

import ast

from ._scan import assert_allowlisted, parse, python_sources, rel

MAX_LINES = 60
MAX_PARAMS = 6
_EXEMPT_PREFIXES = ("data/seeds/",)
_ROUTE_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "websocket",
                  "api_route", "route"}

Fn = ast.FunctionDef | ast.AsyncFunctionDef


def _is_route_handler(fn: Fn) -> bool:
    return any(
        isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in _ROUTE_METHODS
        for d in fn.decorator_list
    )


def _param_count(fn: Fn) -> int:
    a = fn.args
    named = [*a.posonlyargs, *a.args, *a.kwonlyargs]
    if named and named[0].arg in {"self", "cls"}:
        named = named[1:]
    return len(named) + bool(a.vararg) + bool(a.kwarg)


def _functions(tree: ast.Module):
    """Yield ``(qualname, fn)`` for every function, nested ones included."""
    def walk(node: ast.AST, prefix: str):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = f"{prefix}{child.name}"
                yield q, child
                yield from walk(child, f"{q}.")
            elif isinstance(child, ast.ClassDef):
                yield from walk(child, f"{prefix}{child.name}.")
            else:
                yield from walk(child, prefix)
    yield from walk(tree, "")


def _size_offenders(kind: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in python_sources():
        r = rel(path)
        if r.startswith(_EXEMPT_PREFIXES):
            continue
        for qual, fn in _functions(parse(path)):
            if _is_route_handler(fn):
                continue
            if kind == "long":
                n = fn.end_lineno - fn.lineno + 1
                if n > MAX_LINES:
                    out[f"{r}::{qual}"] = f"{n} lines (max {MAX_LINES})"
            else:
                n = _param_count(fn)
                if n > MAX_PARAMS:
                    out[f"{r}::{qual}"] = f"{n} parameters (max {MAX_PARAMS})"
    return out


def long_function_offenders() -> dict[str, str]:
    return _size_offenders("long")


def wide_function_offenders() -> dict[str, str]:
    return _size_offenders("wide")


def test_function_length() -> None:
    assert_allowlisted("function_length", long_function_offenders())


def test_function_width() -> None:
    assert_allowlisted("function_width", wide_function_offenders())
