"""Shared result-assembly helper so specialists stay thin.

Handles the three universal branches (grounded data / conversational / failed-tool) once;
each specialist supplies only a ``claim_builder`` that turns its grounded tool results into
provenance-carrying claims with code-computed flags.
"""

from __future__ import annotations

from typing import Any, Callable

from chennai_platform.contracts import AgentStatus, Claim, DataQuality
from chennai_platform.shared.formatting import format_fx_money

from .gateway import ToolInvocation
from .guard import ToolFirstGuard


def money_claim_text(label: str, usd: float, *, currency: str = "USD", native: float | None = None,
                     rate: float | None = None, fx_as_of: str | None = None) -> str:
    """Grounded money phrase: USD for USD-booked, native + USD + rate + FX as-of otherwise (WS1)."""
    return f"{label} {format_fx_money(usd, currency, native, rate, fx_as_of)}"


def document_claims(grounded: dict, list_tool: str, get_tool: str) -> list[Claim]:
    """Confluence-style document claims (S14) reusable across work agents (Phase 4 WS3).

    ``list_tool`` grounds a document listing; ``get_tool`` grounds one document's full body + all
    its comments. Both carry per-claim provenance so the answer stays traceable.
    """
    claims: list[Claim] = []
    docs = grounded.get(list_tool)
    if docs is not None:
        src, as_of, dq = docs["source_system"], docs["as_of_date"], DataQuality(docs["data_quality"])
        for d in docs.get("items", []):
            links = ", ".join(d.get("linked_issue_keys", []))
            claims.append(Claim(
                text=(f"[{d['doc_id']}] {d['title']} — {d['space']} space, by {d['author']}"
                      + (f"; links {links}" if links else "") + f" (updated {d.get('updated_at', '')})."),
                value=None, unit=None, source_system=src, tool=list_tool, as_of_date=as_of, data_quality=dq,
            ))
    detail = grounded.get(get_tool)
    if detail is not None:
        src, as_of, dq = detail["source_system"], detail["as_of_date"], DataQuality(detail["data_quality"])
        doc = detail["document"]
        claims.append(Claim(
            text=f"[{doc['doc_id']}] {doc['title']} (by {doc['author']}): {doc['body']}",
            value=None, unit=None, source_system=src, tool=get_tool, as_of_date=as_of, data_quality=dq,
        ))
        for c in detail.get("comments", []):
            claims.append(Claim(
                text=f"Comment on {doc['doc_id']} by {c['author']} ({c['created_at']}): {c['body']}",
                value=None, unit=None, source_system=src, tool=get_tool, as_of_date=as_of, data_quality=dq,
            ))
    return claims


def fx_rate_claims(fx_data: dict, tool: str) -> list[Claim]:
    """Grounded FX mid-rate claims (Phase 4 WS1/WS3): one per quote currency in the response."""
    src, as_of, dq = fx_data["source_system"], fx_data["as_of_date"], DataQuality(fx_data["data_quality"])
    claims: list[Claim] = []
    for r in fx_data.get("items", []):
        claims.append(Claim(
            text=(f"FX mid-rate {r['quote_currency']}/{r['base_currency']} is {r['rate']:g} "
                  f"(USD per 1 {r['quote_currency']}) as of {r['as_of_date']}."),
            value=float(r["rate"]), unit="rate", source_system=src, tool=tool,
            as_of_date=r["as_of_date"], data_quality=dq,
        ))
    return claims

# claim_builder(grounded: dict[tool_name, data]) -> (claims, warnings)
ClaimBuilder = Callable[[dict[str, dict]], tuple[list[Claim], list[str]]]


def build_standard_result(
    guard: ToolFirstGuard,
    invocations: list[ToolInvocation],
    data_tools: list[str],
    claim_builder: ClaimBuilder,
    nudge: str,
    source_display: str,
) -> tuple[AgentStatus, list[Claim], list[str], list[str]]:
    """Assemble a specialist result from grounded tool data (or report the limitation).

    - grounded data present  -> OK + claims (+ warnings) from ``claim_builder``
    - a data tool was tried and failed -> FAILED + an honest, nudging limitation
    - no data tool needed (greeting/off-topic) -> OK with no claims (runtime narrates naturally)
    """
    grounded = {t: guard.get(t) for t in data_tools if guard.get(t) is not None}
    if not grounded:
        failed = [i for i in invocations if not i.ok]
        if failed:
            last = failed[-1]
            return (
                AgentStatus.FAILED, [], [],
                [f"I couldn't pull that from {last.tool} (source: {source_display}) — "
                 f"{last.error_code}. {nudge}"],
            )
        return AgentStatus.OK, [], [], []
    claims, warnings = claim_builder(grounded)
    if not claims:
        return AgentStatus.OK, [], [], []
    return AgentStatus.OK, claims, warnings, []
