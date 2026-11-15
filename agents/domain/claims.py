"""Credit-risk claim builders shared by several specialists (moved out of the harness in T4.4, R-29).

FX mid-rate claims, Confluence-style document claims, FX-aware money phrasing and the LimMon
hierarchy roll-up are domain knowledge, not runtime machinery, so they live here beside the
thresholds and labels rather than in ``agents._runtime.results``.
"""

from __future__ import annotations

from chennai_platform.contracts import Claim, DataQuality
from chennai_platform.shared.formatting import format_fx_money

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
            as_of_date=r["as_of_date"], data_quality=dq, date_labelled=True,
        ))
    return claims

