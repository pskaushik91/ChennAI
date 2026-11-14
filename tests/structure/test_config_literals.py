"""Standard 1 — endpoints and environment are defined once (refactor plan T0.4; R-01, R-02)."""

from __future__ import annotations

import ast
import re

from ._scan import ROOT, assert_allowlisted, parse, python_sources, rel, sites_key, text_sources

# A host name, or one of the stack's ports — after `:` or standing alone as a token. The plan's
# original pattern required `host:port`, which missed bare ports (`port: 5173`, `for port in 8101 …`).
HOST_LITERAL = re.compile(r"localhost|127\.0\.0\.1")
PORTS = frozenset({8101, 8102, 8103, 8104, 8105, 8106, 8200, 8300, 8400, 5173})
PORT_TOKEN = re.compile(r"(?<![\w.])(%s)(?!\w)" % "|".join(map(str, sorted(PORTS))))

# Where an endpoint literal is allowed to live: the config data itself, the one settings reader,
# the generated UI files, and three UI modules that are documentation rendered as data. (Until T1.1
# every `settings.py` was exempt by name; once they read config/services.toml that became a hole.)
_HOST_EXEMPT_DIRS = ("config/",)
_HOST_EXEMPT_FILES = {"platform/chennai_platform/shared/settings.py"}
_HOST_EXEMPT_NAMES = {"architecture.ts", "techstack.ts", "grounding.ts"}

# The only modules that may read the process environment.
ENV_READERS = {
    "platform/chennai_platform/shared/settings.py",
    "platform/chennai_platform/shared/config.py",
    "platform/chennai_platform/contracts/faults.py",
}


def _host_exempt(r: str) -> bool:
    name = r.rsplit("/", 1)[-1]
    return (r.startswith(_HOST_EXEMPT_DIRS) or r in _HOST_EXEMPT_FILES or name in _HOST_EXEMPT_NAMES
            or name.endswith(".generated.ts"))


def _docstring_ids(tree: ast.Module) -> set[int]:
    nodes = [tree, *(n for n in ast.walk(tree)
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))]
    return {id(n.body[0].value) for n in nodes
            if n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}


def _py_host_lines(path) -> list[int]:
    """Code literals only: a docstring or comment that names a port is documentation, not config."""
    tree = parse(path)
    skip = _docstring_ids(tree)
    lines: set[int] = set()
    for n in ast.walk(tree):
        if not isinstance(n, ast.Constant) or id(n) in skip:
            continue
        v = n.value
        if (isinstance(v, int) and not isinstance(v, bool) and v in PORTS) or (
                isinstance(v, str) and (HOST_LITERAL.search(v) or PORT_TOKEN.search(v))):
            lines.add(n.lineno)
    return sorted(lines)


def _text_host_lines(path) -> list[int]:
    out = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        code = line.strip()
        if code.startswith(("#", "//", "*", "/*")):
            continue
        if HOST_LITERAL.search(code) or PORT_TOKEN.search(code):
            out.append(i)
    return out


def host_literal_offenders() -> dict[str, str]:
    out: dict[str, str] = {}
    for path in python_sources() + text_sources(".ts", ".tsx", ".sh"):
        r = rel(path)
        if _host_exempt(r):
            continue
        lines = _py_host_lines(path) if r.endswith(".py") else _text_host_lines(path)
        if lines:
            out[sites_key(r, lines)] = f"lines {lines}"
    return out


def _is_environ(node: ast.AST) -> bool:
    return (isinstance(node, ast.Attribute) and node.attr in {"environ", "getenv"}
            and isinstance(node.value, ast.Name) and node.value.id == "os")


def _passthrough_ids(tree: ast.Module) -> set[int]:
    """``dict(os.environ)``: handing the WHOLE environment to a child process is not a read."""
    return {
        id(node.args[0]) for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "dict" and len(node.args) == 1 and _is_environ(node.args[0])
    }


def env_read_offenders() -> dict[str, str]:
    out: dict[str, str] = {}
    for path in python_sources():
        r = rel(path)
        if r in ENV_READERS:
            continue
        tree = parse(path)
        exempt = _passthrough_ids(tree)
        lines = sorted({n.lineno for n in ast.walk(tree) if _is_environ(n) and id(n) not in exempt})
        lines += [n.lineno for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
                  and n.module == "os" and any(a.name in {"environ", "getenv"} for a in n.names)]
        if lines:
            out[sites_key(r, sorted(lines))] = f"lines {sorted(lines)}"
    return out


def test_no_host_literals() -> None:
    assert_allowlisted("no_host_literals", host_literal_offenders())


def test_env_read_only_in_settings() -> None:
    assert_allowlisted("env_read_only_in_settings", env_read_offenders())


def test_scan_sees_the_tree() -> None:
    """A guard over an empty file list passes vacuously; make sure the scan is not empty."""
    assert len(python_sources()) > 100
    assert (ROOT / "config" / "models.toml").exists()
