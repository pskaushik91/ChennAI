"""Run-scoped state, passed as two typed arguments instead of a long positional list (T4.1, R-35).

``TurnRequest`` is what the user asked; ``RunContext`` is what this run has to answer it with. Both
are frozen: a specialist cannot mutate the context the orchestrator handed it, and a value that
changes per call (the guard, the ledger) is never smuggled in here.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Protocol

from chennai_platform.contracts.chat import ChatTurn
from chennai_platform.contracts.retrieval import ResolvedEntity
from chennai_platform.shared.settings import Settings, load_settings

from .gateway import GatewayClient
from .resolver import RegistryResolver

if TYPE_CHECKING:  # the client is only a type here; importing it would load httpx for nothing
    from .retrieval_client import RetrievalClient


class ChatLLM(Protocol):
    """What the code needs from an OpenAI-compatible async client: ``chat.completions.create``."""

    chat: Any


def _turns(history: Iterable[Mapping[str, Any] | ChatTurn] | None) -> tuple[ChatTurn, ...]:
    """History as ChatTurns; a dict missing a key gets today's defaults (``user`` / ``""``)."""
    out: list[ChatTurn] = []
    for t in history or ():
        if isinstance(t, ChatTurn):
            out.append(t)
        else:
            out.append(ChatTurn(role=str(t.get("role", "user")), content=str(t.get("content", ""))))
    return tuple(out)


@dataclass(frozen=True)
class TurnRequest:
    question: str
    history: tuple[ChatTurn, ...] = ()
    memory_context: str | None = None
    agent_models: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    # alias as the user typed it -> canonical entity, resolved in code by the orchestrator before
    # fan-out (T7.3, P74). Specialists seed their resolutions from it; the tool stays for misses.
    resolved_entities: Mapping[str, ResolvedEntity] = field(default_factory=lambda: MappingProxyType({}))

    def with_resolved(self, resolved: Mapping[str, ResolvedEntity]) -> TurnRequest:
        return dataclasses.replace(self, resolved_entities=MappingProxyType(dict(resolved)))

    @classmethod
    def build(cls, question: str, history: Iterable[Mapping[str, Any] | ChatTurn] | None = None,
              memory_context: str | None = None,
              agent_models: Mapping[str, str] | None = None) -> TurnRequest:
        """From the loose shapes callers hold today (``list[dict]`` history, optional mapping)."""
        return cls(question=question, history=_turns(history), memory_context=memory_context,
                   agent_models=MappingProxyType(dict(agent_models or {})))


@dataclass(frozen=True)
class RunContext:
    correlation_id: str
    llm: ChatLLM
    default_model: str
    gateway: GatewayClient
    resolver: RegistryResolver
    retrieval: RetrievalClient | None = None
    settings: Settings = field(default_factory=load_settings)

    def model_for(self, agent: str, request: TurnRequest) -> str:
        """The model ``agent`` runs on this turn: a per-request choice (P29), else the default."""
        return request.agent_models.get(agent, self.default_model)
