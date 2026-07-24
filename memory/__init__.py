"""Per-conversation chat-memory knowledge graph (libSQL nodes/edges + recursive CTEs).

A lightweight graph store that makes conversations natural: it links each turn to the entities
it mentions and to light facts about the user, then serves a compact memory context. Scope is
per-conversation (keyed by conversation_id); a new chat uses a new id and starts fresh.
"""

from .store import ConversationMemory

__all__ = ["ConversationMemory"]
