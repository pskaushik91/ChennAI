"""Shared agent runtime: the tool-first harness, the tool loop, the gateway clients, the resolver
and the grounding guard. Domain knowledge (claim builders, the persona, thresholds) lives in
``agents.domain``, never here."""

from .context import ChatLLM, RunContext, TurnRequest
from .gateway import (
    GatewayClient,
    GatewayToolClient,
    StdioGatewayToolClient,
    ToolInvocation,
    make_gateway_client,
)
from .guard import ToolFirstGuard
from .harness import AgentSpec, run_agent, specialist_entry
from .resolver import RegistryResolver
from .results import BuiltResult, build_standard_result, failure_result, material_findings_directive

__all__ = [
    "AgentSpec",
    "BuiltResult",
    "ChatLLM",
    "GatewayClient",
    "GatewayToolClient",
    "RegistryResolver",
    "RunContext",
    "StdioGatewayToolClient",
    "ToolFirstGuard",
    "ToolInvocation",
    "TurnRequest",
    "build_standard_result",
    "failure_result",
    "make_gateway_client",
    "material_findings_directive",
    "run_agent",
    "specialist_entry",
]
