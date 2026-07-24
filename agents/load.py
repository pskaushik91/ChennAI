"""Load a specialist agent module by name (component dirs use hyphens)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

_AGENTS_DIR = Path(__file__).resolve().parent

_AGENT_FILES = {
    "nse-stress": _AGENTS_DIR / "nse-stress" / "agent.py",
    "limmon": _AGENTS_DIR / "limmon" / "agent.py",
    "jira": _AGENTS_DIR / "jira" / "agent.py",
    "capital-rwa": _AGENTS_DIR / "capital-rwa" / "agent.py",
    "gsst-hvar": _AGENTS_DIR / "gsst-hvar" / "agent.py",
    "release-notes": _AGENTS_DIR / "release-notes" / "agent.py",
}


def load_agent_module(name: str) -> ModuleType:
    path = _AGENT_FILES.get(name)
    if path is None or not path.exists():
        raise ValueError(f"Unknown or unbuilt agent '{name}' (looked for {path}).")
    spec = importlib.util.spec_from_file_location(f"chennai_agent_{name.replace('-', '_')}", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module
