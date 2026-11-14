"""Shared result-assembly helper so specialists stay thin.

Handles the three universal branches (grounded data / conversational / failed-tool) once;
each specialist supplies only a ``claim_builder`` that turns its grounded tool results into
provenance-carrying claims with code-computed flags.
"""

from __future__ import annotations

from typing import Callable

from chennai_platform.contracts import AgentErrorCode, AgentStatus, Claim, DataQuality
from chennai_platform.shared.formatting import format_fx_money

from .gateway import ToolInvocation
from .guard import ToolFirstGuard
from .tools import RuntimeTool

# Breach severity as stored by LimMon, ordered least → most severe. Ranking lives here (not in a
# prompt) because "what is this counterparty's limit status?" is a CLASSIFICATION, and root rule 11
# requires classifications be computed in code from the values.
_STATUS_RANK: dict[str, int] = {"NONE": 0, "WARNING": 1, "BREACH": 2, "CRITICAL": 3}


def hierarchy_status_rollup(rows: list[dict]) -> dict | None:
    """Worst stored breach status across a limit hierarchy, with the row that carries it.

    A hierarchy (entity » sub-entity » product) can be clean at the top and in hard breach at a
    product sub-limit. Answering from any single row — the first, the entity, the most prominent —
    is wrong: the counterparty's status is the WORST status in the tree. Without this rollup the flat
    row list leaves that determination to the narrator, which is exactly how a breached sub-limit gets
    reported as "no breach" while the code-computed severity badge says BREACH.

    Returns ``{"status", "rank", "row", "clean"}``, or None when there are no ranked rows.
    """
    ranked = [(_STATUS_RANK[s], r) for r in rows if (s := str(r.get("breach_status", ""))) in _STATUS_RANK]
    if not ranked:
        return None
    rank, row = max(ranked, key=lambda pair: pair[0])
    return {
        "status": str(row["breach_status"]),
        "rank": rank,
        "row": row,
        "clean": rank == _STATUS_RANK["NONE"],
    }


def material_findings_directive(warnings: list[str]) -> str:
    """Render code-computed warnings as a binding instruction for a narration/synthesis prompt.

    ``warnings`` are derived in code from the values (e.g. a HARD BREACH row), so they are ground
    truth about what is materially wrong. Without this the model sees only the flat row list and may
    answer a "is X in breach?" question from the top of a hierarchy — reporting the entity level's
    clean status while a breached product sub-limit sits further down the same list. That reads as a
    clean bill of health and contradicts the code-computed severity badge the UI renders.

    Returns "" when there is nothing to assert, so prompts are unchanged in the common case.
    """
    if not warnings:
        return ""
    lines = "\n".join(f"- {w}" for w in warnings)
    return (
        "\n\nMATERIAL FINDINGS (computed in code from the values fetched this turn — binding, not "
        f"optional):\n{lines}\n"
        "You MUST surface every finding above and MUST NOT contradict one. Specifically: never report "
        "a single overall breach/limit status when a finding reports a breach — name the level that is "
        "in breach and its hard/soft type. A clean status at one level of a hierarchy NEVER cancels a "
        "breach at another level, so 'no breach' is wrong whenever any finding above reports one."
    )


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
    # Each rate row carries its own as_of_date, which is what the claims cite — the envelope's
    # as_of_date is deliberately not used here.
    src, dq = fx_data["source_system"], DataQuality(fx_data["data_quality"])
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
    - **entity resolution failed and nothing recovered** -> FAILED + a limitation naming what
      could not be identified (P52 follow-up)
    - no data tool needed (greeting/off-topic) -> OK with no claims (runtime narrates naturally)

    The third case used to fall into the fourth, because a failed ``resolve_counterparty`` never
    reached ``invocations``. A specialist that could not identify the entity therefore looked
    exactly like one that was never asked a data question. Note the ordering that makes the fix
    safe: this branch runs only when ``results`` is empty, so a specialist that fails resolution
    and then RECOVERS — as ``nse-stress`` does via ``credit_risk.list_counterparties`` — still
    returns OK with its claims.
    """
    results = {t: guard.get_all(t) for t in data_tools if guard.get(t) is not None}
    if not results:
        failed = [i for i in invocations if not i.ok]
        if failed:
            last = failed[-1]
            if last.tool == RuntimeTool.RESOLVE:
                # Entity resolution failed and nothing was recovered, so this specialist has
                # nothing to say. Report that plainly instead of returning a silent OK: on a
                # cross-domain turn the orchestrator rolls this up to PARTIAL, which is what
                # stops the final answer from appearing to cover a domain nobody queried.
                asked = (last.error_message or "").strip()
                named = f" “{asked}”" if asked else ""
                opening = (f"More than one counterparty matches{named}"
                           if last.error_code == AgentErrorCode.ENTITY_AMBIGUOUS
                           else f"I couldn't identify a counterparty matching{named}")
                return (
                    AgentStatus.FAILED, [], [],
                    [f"{opening}, so I have no {source_display} data to report for it. Give me "
                     f"the counterparty ID or an exact alias and I'll pull it. {nudge}"],
                )
            return (
                AgentStatus.FAILED, [], [],
                [f"I couldn't pull that from {last.tool} (source: {source_display}) — "
                 f"{last.error_code}. {nudge}"],
            )
        return AgentStatus.OK, [], [], []

    # A trend turn calls the same tool once per reporting date (P41), so build claims once per
    # "round" of results rather than only from the last call. A tool called fewer times simply
    # contributes to the earlier rounds, so nothing is duplicated. Single-call turns — the
    # overwhelmingly common case — produce exactly one round and behave as before.
    rounds = max(len(v) for v in results.values())
    claims: list[Claim] = []
    warnings: list[str] = []
    for i in range(rounds):
        round_data = {t: v[i] for t, v in results.items() if i < len(v)}
        round_claims, round_warnings = claim_builder(round_data)
        claims.extend(round_claims)
        if i == rounds - 1:
            # Warnings describe the CURRENT state; historical breaches are narrated, not banner-ed.
            warnings.extend(round_warnings)
    if not claims:
        return AgentStatus.OK, [], [], []
    return AgentStatus.OK, _label_multi_date(claims), warnings, []


def _label_multi_date(claims: list[Claim]) -> list[Claim]:
    """Stamp the as-of date into claim text when a tool produced claims for several dates.

    Without this, two dates' figures read as contradictory assertions about the same thing.
    Only touches claims whose tool actually spans multiple dates.
    """
    dates_by_tool: dict[str, set[str]] = {}
    for c in claims:
        dates_by_tool.setdefault(c.tool, set()).add(c.as_of_date)
    multi = {tool for tool, dates in dates_by_tool.items() if len(dates) > 1}
    if not multi:
        return claims
    out: list[Claim] = []
    for c in claims:
        if c.tool in multi and c.as_of_date not in c.text:
            out.append(c.model_copy(update={"text": f"[as of {c.as_of_date}] {c.text}"}))
        else:
            out.append(c)
    return out
