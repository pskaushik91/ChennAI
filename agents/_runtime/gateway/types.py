"""Gateway client types: the call outcome, the descriptor shape, and the client Protocol (T4.5)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, TypedDict


class ToolDescriptor(TypedDict, total=False):
    """One tool as discovery returns it. HTTP adds ``domain``/``output_schema``/``source_system``."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolInvocation:
    """Outcome of one gateway tool call.

    ``arguments`` and ``duration_ms`` (P58) are stamped by the caller in ``harness.py`` once, after
    the call returns — not inside the two transport clients, which would duplicate the logic.
    """

    tool: str
    ok: bool
    data: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    arguments: dict[str, Any] | None = None
    duration_ms: float | None = None


class GatewayClient(Protocol):
    """What the agent layer needs from a gateway transport. Both clients satisfy it."""

    async def list_tools(self, agent: str | None = None) -> list[ToolDescriptor]: ...

    async def invoke(self, tool_name: str, arguments: dict[str, Any], agent: str | None,
                     correlation_id: str) -> ToolInvocation: ...

    async def aclose(self) -> None: ...
