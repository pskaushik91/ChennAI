"""Shared scanning helpers for the structural guard suite (refactor plan T0.4, P65).

Pure ``ast`` + ``git`` — no first-party import, no stack, no network — so a guard can never pass
because the code it inspects failed to import.

The allowlist contract: every guard computes its offenders on the WHOLE tree, then calls
:func:`assert_allowlisted`, which fails on a new offender **and** on a stale entry. The second half
is what makes a later task delete its own entries: an entry whose offence is gone fails the suite.
"""

from __future__ import annotations

import ast
import subprocess
import tomllib
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALLOWLIST = Path(__file__).resolve().parent / "allowlist.toml"

# Generated seed output is data, not code.
_EXCLUDED_PREFIXES = ("data/seeds/_out/",)

# Directories that are import roots of their own (P5: package names under them are unique). A
# file's module name is its path relative to the longest matching root; everything else is
# relative to the repo root.
_IMPORT_ROOTS = (
    "platform",
    "mcp/shared-gateway",
    "interfaces/api",
    "services/madrisk-credit",
    "services/stress-analyzer",
    "services/limmon",
    "services/marina",
    "services/atlas-lineage",
    "services/work-management",
    "tests/evaluation",
)


@cache
def _tracked(*patterns: str) -> tuple[str, ...]:
    """Tracked AND untracked-but-not-ignored files: work is often uncommitted while it is checked."""
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", *patterns],
        cwd=ROOT, check=True, capture_output=True, text=True,
    ).stdout
    files = sorted({line for line in out.splitlines() if line})
    return tuple(f for f in files if not f.startswith(_EXCLUDED_PREFIXES) and (ROOT / f).exists())


def rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def python_sources(include_tests: bool = False) -> list[Path]:
    """Every first-party ``.py`` file; ``tests/`` only when asked."""
    return [
        ROOT / f for f in _tracked("*.py")
        if include_tests or not f.startswith("tests/")
    ]


def text_sources(*suffixes: str) -> list[Path]:
    """Tracked files with the given suffixes (e.g. ``".ts"``), node_modules excluded by gitignore."""
    return [ROOT / f for f in _tracked(*(f"*{s}" for s in suffixes))]


@cache
def parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def module_name(path: Path) -> str:
    """Dotted module name, resolved against the longest matching import root."""
    r = rel(path)
    root = max((p for p in _IMPORT_ROOTS if r.startswith(p + "/")), key=len, default="")
    inner = r[len(root) + 1:] if root else r
    parts = inner.removesuffix(".py").split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _resolve_relative(path: Path, level: int, module: str | None) -> str:
    base = module_name(path).split(".")
    if path.name != "__init__.py":
        base = base[:-1]  # a module's package
    base = base[: len(base) - (level - 1)] if level > 1 else base
    return ".".join([*base, *([module] if module else [])])


def imports_of(path: Path) -> set[str]:
    """Absolute module names imported anywhere in the file, function-level imports included.

    ``from pkg import name`` yields both ``pkg`` and ``pkg.name``; callers keep whichever is a
    real module (``name`` may be an attribute rather than a submodule).
    """
    found: set[str] = set()
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            mod = (_resolve_relative(path, node.level, node.module) if node.level
                   else node.module or "")
            found.add(mod)
            found.update(f"{mod}.{alias.name}" for alias in node.names if alias.name != "*")
    return {m for m in found if m}


def from_imports(path: Path) -> list[tuple[int, str, str]]:
    """``(line, absolute module, imported name)`` for every ``from X import Y`` in the file."""
    out: list[tuple[int, str, str]] = []
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.ImportFrom):
            mod = (_resolve_relative(path, node.level, node.module) if node.level
                   else node.module or "")
            out.extend((node.lineno, mod, alias.name) for alias in node.names)
    return out


# ---- allowlist ---------------------------------------------------------------------------------
@cache
def _allowlist() -> dict[str, list[dict[str, str]]]:
    with ALLOWLIST.open("rb") as fh:
        return tomllib.load(fh)


def allowlisted(rule: str) -> set[str]:
    """The entries recorded for ``rule``. Each is ``{path, reason, remove_by}``."""
    entries = _allowlist().get(rule, [])
    for e in entries:
        missing = {"path", "reason", "remove_by"} - e.keys()
        assert not missing, f"allowlist [{rule}] entry {e} lacks {sorted(missing)}"
    return {e["path"] for e in entries}


def sites_key(path: str, lines: list[int]) -> str:
    """Key a per-file offence by its site COUNT, so the entry is exact rather than file-wide.

    Keyed on the path alone, an allowlisted file could gain a second endpoint literal or env read
    unnoticed. With the count in the key, adding a site makes a new offender and removing one makes
    the entry stale — either way the allowlist must be edited, so it can only be made to shrink.
    Line numbers stay out of the key: unrelated edits shift them.
    """
    return f"{path}::{len(lines)} site(s)"


def assert_allowlisted(rule: str, offenders: dict[str, str]) -> None:
    """Fail on any offender not allowlisted, and on any allowlist entry that no longer offends.

    ``offenders`` maps a key (a path, or ``path::qualifier``) to a one-line detail for the message.
    """
    allowed = allowlisted(rule)
    new = sorted(set(offenders) - allowed)
    stale = sorted(allowed - set(offenders))
    problems: list[str] = []
    if new:
        problems.append(
            f"{len(new)} new offender(s) for [{rule}] — fix them (adding an allowlist entry after "
            "T0.4 needs an ADR):\n  " + "\n  ".join(f"{k}: {offenders[k]}" for k in new)
        )
    if stale:
        problems.append(
            f"{len(stale)} stale allowlist entr(y/ies) for [{rule}] — the offence is gone, so "
            "delete the entry from tests/structure/allowlist.toml:\n  " + "\n  ".join(stale)
        )
    assert not problems, "\n\n".join(problems)
