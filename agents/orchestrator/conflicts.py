"""F5 — a cross-system disagreement on the same fact is flagged, never averaged (refactor plan T5.4).

Moved as is; T7.1 rewrites it over structured claim facts instead of parsing claim text.
"""

from __future__ import annotations

import re

from chennai_platform.contracts import AgentResult

from agents.domain.tool_names import GatewayTool


def detect_conflicts(results: list[AgentResult]) -> list[str]:
    """F5: same counterparty 'current exposure' differing across madrisk NSE vs LimMon utilized."""
    nse_by_cp: dict[str, float] = {}
    limmon_by_cp: dict[str, float] = {}
    for r in results:
        for c in r.claims:
            if c.tool == GatewayTool.NSE and c.unit == "USD" and "NSE is" in c.text and c.value:
                m = re.search(r"^(.*?) NSE is", c.text)
                if m:
                    nse_by_cp[m.group(1)] = c.value
            if c.tool == GatewayTool.LIMIT_STATUS and "[ENTITY]" in c.text and c.value is not None:
                # entity utilized is embedded; recover from the label (display name before ' —').
                m = re.search(r"^(.*?) — Entity limit", c.text)
                if m and "utilized" in c.text:
                    um = re.search(r"utilized \$([\d.]+)B", c.text)
                    if um:
                        limmon_by_cp[m.group(1)] = float(um.group(1)) * 1e9
    conflicts: list[str] = []
    for name, nse in nse_by_cp.items():
        for lname, util in limmon_by_cp.items():
            if _same_entity(name, lname) and abs(nse - util) > max(nse, util) * 0.02:
                conflicts.append(
                    f"Cross-system conflict for {name}: MadRisk Credit reports current exposure "
                    f"${nse/1e9:.2f}B while LimMon reports utilized ${util/1e9:.2f}B for the same entity. "
                    f"Both are shown with their sources; the figures do not reconcile."
                )
    return conflicts


def _same_entity(a: str, b: str) -> bool:
    return a.split(" (")[0].strip().lower() in b.lower() or b.split(" (")[0].strip().lower() in a.lower()
