"""Every runtime dependency is pinned to the version that was tested (refactor plan T0.2, P64; R-13)."""

from __future__ import annotations

import re
import tomllib

from ._scan import ROOT

# PEP 503 normalisation: case, and runs of `-`, `_`, `.` are equivalent.
_SEP = re.compile(r"[-_.]+")
_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _norm(name: str) -> str:
    return _SEP.sub("-", name).lower()


def _declared() -> set[str]:
    with (ROOT / "platform" / "pyproject.toml").open("rb") as fh:
        project = tomllib.load(fh)["project"]
    reqs = [*project["dependencies"], *project.get("optional-dependencies", {}).get("dev", [])]
    return {_norm(_NAME.match(r).group(1)) for r in reqs}   # drops extras and version specifiers


def _pinned() -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in (ROOT / "constraints.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            assert "==" in line and "@" not in line, f"constraints.txt: not an exact pin: {line!r}"
            name, version = line.split("==", 1)
            pins[_norm(name)] = version
    return pins


def test_every_runtime_dependency_is_constrained() -> None:
    missing = _declared() - set(_pinned())
    assert not missing, f"declared in platform/pyproject.toml but not pinned in constraints.txt: {sorted(missing)}"


def test_constraints_are_exact_pins() -> None:
    assert len(_pinned()) > 20   # a freeze, not a hand-written subset
