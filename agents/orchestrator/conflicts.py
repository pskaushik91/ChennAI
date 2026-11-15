"""F5 — a cross-system disagreement on the same fact is flagged, never averaged (T5.4, T7.1).

Compares the structured ``Claim.fact`` the builders set (P72) — same canonical ``entity_id`` and
as-of date, the
MadRisk NSE against the LimMon ENTITY-level utilized amount. Claim prose is never parsed, so
rewording a claim cannot silently disable the check (BUG-11).
"""

from __future__ import annotations

from chennai_platform.contracts import AgentResult, ClaimFact, ClaimMetric

_TOLERANCE = 0.02  # a gap above 2% of the larger figure is a conflict, not rounding


def _facts(results: list[AgentResult], metric: ClaimMetric) -> dict[tuple[str, str], ClaimFact]:
    """``(entity_id, as_of_date) -> fact``: two systems disagree only about the SAME date's figure."""
    return {(c.fact.entity_id, c.as_of_date): c.fact for r in results for c in r.claims
            if c.fact is not None and c.fact.metric == metric}


def detect_conflicts(results: list[AgentResult]) -> list[str]:
    """F5: one counterparty's current exposure differing between MadRisk NSE and LimMon utilized."""
    utilized = _facts(results, ClaimMetric.LIMIT_UTILIZED)
    conflicts: list[str] = []
    for key, nse in _facts(results, ClaimMetric.NSE).items():
        util = utilized.get(key)
        if util is None or abs(nse.value - util.value) <= max(nse.value, util.value) * _TOLERANCE:
            continue
        name = nse.entity_name or util.entity_name or key[0]
        conflicts.append(
            f"Cross-system conflict for {name}: MadRisk Credit reports current exposure "
            f"${nse.value/1e9:.2f}B while LimMon reports utilized ${util.value/1e9:.2f}B for the same entity. "
            f"Both are shown with their sources; the figures do not reconcile."
        )
    return conflicts
