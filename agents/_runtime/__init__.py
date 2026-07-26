"""Shared agent runtime: tool-first loop, gateway client, resolver, grounding guard."""

from .gateway import GatewayToolClient, StdioGatewayToolClient, ToolInvocation, make_gateway_client
from .resolver import RegistryResolver
from .guard import ToolFirstGuard
from .loop import AgentSpec, run_agent
from .results import (
    build_standard_result,
    document_claims,
    fx_rate_claims,
    hierarchy_status_rollup,
    material_findings_directive,
    money_claim_text,
)

__all__ = [
    "GatewayToolClient",
    "StdioGatewayToolClient",
    "make_gateway_client",
    "ToolInvocation",
    "RegistryResolver",
    "ToolFirstGuard",
    "AgentSpec",
    "run_agent",
    "build_standard_result",
    "document_claims",
    "fx_rate_claims",
    "hierarchy_status_rollup",
    "material_findings_directive",
    "money_claim_text",
]
