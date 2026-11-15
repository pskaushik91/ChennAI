"""Load a specialist agent module by its wire name (refactor plan T3.2, R-27).

Specialists are ordinary packages (``agents/nse_stress/``), so this is ``importlib.import_module``
of the roster's ``AgentInfo.module``. Python's import system is the cache and its import lock
makes concurrent first imports safe — what the hand-rolled cache and lock did before (P45).
The two function names stay as the seam callers and tests already use.
"""

from __future__ import annotations

import importlib
from types import ModuleType

from agents.roster import ROSTER, info


def load_agent_module(name: str) -> ModuleType:
    """The specialist's ``agent`` module. ``ValueError`` for a name not in the roster."""
    return importlib.import_module(info(name).module)


def preload_all() -> None:
    """Import every specialist up front so the first fan-out never imports six modules at once.

    Best-effort: a broken specialist is skipped, because preloading is a startup optimisation and
    must never stop the API from coming up.
    """
    for agent in ROSTER:
        try:
            load_agent_module(agent.name)
        except Exception:  # noqa: BLE001 — a broken specialist must not block startup
            pass
