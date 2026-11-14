"""Every tool name the agent layer uses, defined once (T1.3, R-07).

Three families: the gateway's data tools (``GatewayTool``, asserted equal to the gateway registry by
a contract test), the runtime's synthetic tools (``RuntimeTool``, defined in the harness and
re-exported here), and the orchestrator's Atlatica lookups as the ledger records them
(``KnowledgeTool``). Members are ``StrEnum``s, so they compare, format and serialise as their value.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from agents._runtime.tools import RuntimeTool

from .labels import source_label

__all__ = ["DOMAIN_SOURCE", "GatewayTool", "KnowledgeTool", "RuntimeTool", "tool_source_label"]


class GatewayTool(StrEnum):
    NSE = "credit_risk.get_nse"
    EXPOSURE_PRODUCTS = "credit_risk.get_exposure_products"
    LIST_COUNTERPARTIES = "credit_risk.list_counterparties"
    INTRADAY = "credit_risk.get_intraday"
    UTILIZATION_OVERVIEW = "credit_risk.get_utilization_overview"
    LIST_SCENARIOS = "stress.list_scenarios"
    SCENARIO = "stress.get_scenario"
    LIMIT_STATUS = "limits.get_status"
    BREACHES = "limits.get_breaches"
    LIMIT_AUDIT = "limits.get_limit_audit"
    CAPITAL = "marina.get_capital"
    HVAR = "marina.get_hvar"
    GSST = "marina.get_gsst"
    RWA = "marina.get_rwa"
    DESK_RWA = "marina.get_desk_rwa"
    RUN_QUERY = "marina.run_query"
    FX_RATES = "marina.get_fx_rates"
    ISSUES = "work.get_issues"
    RELEASES = "work.get_releases"
    LIST_DOCUMENTS = "work.list_documents"
    GET_DOCUMENT = "work.get_document"
    METADATA = "lineage.get_metadata"


class KnowledgeTool(StrEnum):
    """The Atlatica lookups, named as the tool-call ledger records them."""

    SEARCH = "atlatica.search"
    CONCEPT = "atlatica.concept"
    LINEAGE = "atlatica.lineage"
    VARIANCE = "atlatica.variance"
    RESOLVE_ENTITY = "atlatica.resolve_entity"


#: A gateway tool's namespace → the canonical source system that serves it (contract-tested
#: against the registry). Used to attribute a failed call to its real system (T4.6, BUG-5).
DOMAIN_SOURCE: Final[Mapping[str, str]] = MappingProxyType({
    "credit_risk": "madrisk-credit",
    "stress": "stress-analyzer",
    "limits": "lms",
    "marina": "marina",
    "work": "work-management",
    "lineage": "atlas-lineage",
})


def tool_source_label(tool: str) -> str:
    """Display label of the system behind ``tool``; a tool outside a gateway namespace is itself."""
    source = DOMAIN_SOURCE.get(tool.split(".", 1)[0])
    return source_label(source) if source else tool
