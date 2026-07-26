"""Load a specialist agent module by name (component dirs use hyphens)."""

from __future__ import annotations

import importlib.util
import threading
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


# Specialist modules are executed once and reused (P45). The orchestrator fans out to several
# specialists concurrently, and re-running `exec_module` per call would race on import side
# effects — so caching is a correctness prerequisite for parallelism, not an optimisation.
_MODULE_CACHE: dict[str, ModuleType] = {}
_CACHE_LOCK = threading.Lock()


def load_agent_module(name: str) -> ModuleType:
    path = _AGENT_FILES.get(name)
    if path is None or not path.exists():
        raise ValueError(f"Unknown or unbuilt agent '{name}' (looked for {path}).")
    cached = _MODULE_CACHE.get(name)
    if cached is not None:
        return cached
    with _CACHE_LOCK:
        cached = _MODULE_CACHE.get(name)  # another caller may have won the race
        if cached is not None:
            return cached
        spec = importlib.util.spec_from_file_location(
            f"chennai_agent_{name.replace('-', '_')}", path
        )
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        _MODULE_CACHE[name] = module
        return module


def preload_all() -> None:
    """Warm the cache so the first fan-out never executes six modules at once.

    Missing/unbuilt agents are skipped: preloading is a startup optimisation and must never
    stop the API from coming up.
    """
    for name in _AGENT_FILES:
        try:
            load_agent_module(name)
        except Exception:  # noqa: BLE001 — a broken specialist must not block startup
            pass
