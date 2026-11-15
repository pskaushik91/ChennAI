"""Gateway clients for agents — the only data path to source systems.

Two transports (decision P24), selected by ``GATEWAY_TRANSPORT`` (default ``http``):

- ``http``  — the Phase-1/2 JSON tool surface on port 8300 (kept for tests).
- ``stdio`` — a real MCP (JSON-RPC over stdio) client holding one **persistent** session per
  agent identity (``GATEWAY_AGENT``), preserving the scope guard, namespacing, envelopes,
  and structured errors bit-for-bit (both transports share the gateway's ``execute_tool``
  core). The correlation ID travels per call in the request's ``_meta``, the stdio analogue
  of HTTP's ``X-Correlation-ID`` header.

Both clients expose the same interface (``list_tools``/``invoke``), so the agent
runtime, grounding guard, and provenance handling are transport-agnostic.
"""

from __future__ import annotations

from chennai_platform.shared.settings import Settings, load_settings

from .http import GatewayToolClient
from .stdio import StdioGatewayToolClient
from .types import GatewayClient, ToolDescriptor, ToolInvocation

__all__ = ["GatewayClient", "GatewayToolClient", "StdioGatewayToolClient", "ToolDescriptor",
           "ToolInvocation", "make_gateway_client"]


def make_gateway_client(settings: Settings | None = None) -> GatewayClient:
    """Transport-selected gateway client (P24): ``gateway_transport`` = stdio | http (default http)."""
    settings = settings or load_settings()
    if settings.gateway_transport == "stdio":
        return StdioGatewayToolClient(timeout=settings.timeouts.gateway_stdio)
    return GatewayToolClient(timeout=settings.timeouts.gateway_http)
