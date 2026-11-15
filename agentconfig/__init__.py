"""The Agent Canvas store: saved agent-configuration edits as append-only revisions (libSQL).

A pure store, mirroring ``memory/``: it persists ``AgentConfigDocument`` revisions and validates
nothing. The API owns validation and is its only consumer (P81).
"""

from .store import AgentConfigStore, StaleRevision

__all__ = ["AgentConfigStore", "StaleRevision"]
