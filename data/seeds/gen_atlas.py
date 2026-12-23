"""ATLAS metadata & lineage seed generation (drives S5 lineage, F2 ambiguity, F3 stale).

Domains, attributes (definitions + ownership + data-quality, ≥1 STALE), entity alias mappings
(including the deliberately ambiguous 'Meridian' → 2 candidates), and field-level lineage edges
(the NSE chain: SLAM feed → Risk Engine → Netting Engine → MadRisk Credit → NSE).
"""

from __future__ import annotations

from typing import Any

from data.canonical.loader import Registry

_DOMAINS = [
    {"domain_id": "DOM-CREDIT", "name": "Counterparty Credit", "type": "Core", "owning_system": "madrisk-credit"},
    {"domain_id": "DOM-STRESS", "name": "Stress Testing", "type": "CALCULATION", "owning_system": "stress-analyzer"},
    {"domain_id": "DOM-LIMITS", "name": "Limit Management", "type": "Core", "owning_system": "lms"},
    {"domain_id": "DOM-MARKET", "name": "Market Risk", "type": "Core", "owning_system": "marina"},
    {"domain_id": "DOM-CAPITAL", "name": "Capital & RWA", "type": "REPORT", "owning_system": "marina"},
    {"domain_id": "DOM-GOV", "name": "Data Governance", "type": "Core", "owning_system": "atlas-lineage"},
]

# attribute_id, name, physical_name, type, definition, domain_id, owner, data_quality
_ATTRIBUTES = [
    ("ATTR-NSE", "NSE", "net_stress_exposure", "currency",
     "Net Stress Exposure: counterparty exposure after netting agreements and posted collateral, under stress.",
     "DOM-CREDIT", "Group Credit Risk", "COMPLETE"),
    ("ATTR-LIMIT", "Credit Limit", "approved_credit_limit", "currency",
     "The approved credit limit for a counterparty relationship.",
     "DOM-CREDIT", "Group Credit Risk", "COMPLETE"),
    ("ATTR-UTIL", "Utilization %", "utilization_pct", "percent",
     "NSE expressed as a percentage of the approved credit limit.",
     "DOM-CREDIT", "Group Credit Risk", "COMPLETE"),
    ("ATTR-COLL", "Collateral", "posted_collateral", "currency",
     "Collateral posted by a counterparty that reduces net exposure.",
     "DOM-CREDIT", "Group Credit Risk", "COMPLETE"),
    ("ATTR-STRESSED-NSE", "Stressed NSE", "stressed_nse", "currency",
     "Counterparty exposure recomputed under a named stress scenario.",
     "DOM-STRESS", "Market & Credit Stress Team", "COMPLETE"),
    ("ATTR-LIMIT-BREACH", "Limit Breach", "breach_status", "category",
     "Classification of a limit as NONE, WARNING, BREACH, or CRITICAL against its threshold.",
     "DOM-LIMITS", "Limit Monitoring (LimMon)", "COMPLETE"),
    ("ATTR-HVAR", "HVAR", "historical_var", "currency",
     "Historical Value-at-Risk at 99% confidence over a stated holding horizon.",
     "DOM-MARKET", "Market Risk Analytics", "STALE"),  # F3: deliberately stale
    ("ATTR-GSST", "GSST", "gsst_pnl", "currency",
     "Global Stress Scenario Testing: stressed P&L under global stress scenarios.",
     "DOM-MARKET", "Market Risk Analytics", "COMPLETE"),
    ("ATTR-RWA", "RWA", "risk_weighted_assets", "currency",
     "Risk-Weighted Assets by category (credit, market, operational) under Basel III.",
     "DOM-CAPITAL", "Group Risk Finance", "COMPLETE"),
    ("ATTR-CET1", "CET1 Ratio", "cet1_ratio", "percent",
     "Common Equity Tier 1 capital as a percentage of total risk-weighted assets.",
     "DOM-CAPITAL", "Group Risk Finance", "COMPLETE"),
    # ---- Phase 3 (WS4): new metric families + deliberate AI-variance anomaly seeds ----
    ("ATTR-PFE", "PFE", "potential_future_exposure", "currency",
     "Potential Future Exposure: the modelled peak counterparty exposure over the trade horizon.",
     "DOM-CREDIT", "Group Credit Risk", "COMPLETE"),
    # V1 anomaly: low-completeness field (flagged LOW_COMPLETENESS by Atlatica variance).
    ("ATTR-MTM", "Mark-to-Market", "mark_to_market", "currency",
     "Current mark-to-market value of the counterparty portfolio before netting add-ons.",
     "DOM-CREDIT", "Group Credit Risk", "PARTIAL"),
    # V1 anomaly: missing owner (flagged MISSING_OWNER by Atlatica variance).
    ("ATTR-DESK-RWA", "Desk RWA", "desk_rwa", "currency",
     "Risk-Weighted Assets attributed at trading-desk grain, rolling up to business line.",
     "DOM-CAPITAL", "", "COMPLETE"),
    # V1 anomaly: orphan lineage — its domain is retired/unknown (flagged ORPHAN_LINEAGE).
    ("ATTR-XVA", "XVA", "xva_adjustments", "currency",
     "Legacy valuation-adjustment aggregate retained for historical reference.",
     "DOM-RETIRED", "Valuation Adjustments (legacy)", "COMPLETE"),
]

# Business synonyms per metric (P88): what a user may call it. Each term names exactly one metric.
# Case and hyphens do not matter to the matcher, so "risk weighted assets" needs no entry of its own.
_SYNONYMS: dict[str, list[str]] = {
    "ATTR-NSE": ["Net Stress Exposure"],
    "ATTR-LIMIT": ["Approved Limit", "Approved Credit Limit"],
    "ATTR-UTIL": ["Utilization", "Utilisation", "Limit Utilization", "Limit Utilisation"],
    "ATTR-COLL": ["Posted Collateral"],
    "ATTR-STRESSED-NSE": ["Stressed Net Stress Exposure", "Stressed Exposure"],
    "ATTR-LIMIT-BREACH": ["Breach Status"],
    "ATTR-HVAR": ["Historical Value-at-Risk", "Historical VaR", "Value-at-Risk", "VaR"],
    "ATTR-GSST": ["Global Stress Scenario Testing"],
    "ATTR-RWA": ["Risk-Weighted Assets"],
    "ATTR-CET1": ["CET1", "Common Equity Tier 1", "Common Equity Tier 1 Ratio"],
    "ATTR-PFE": ["Potential Future Exposure"],
    "ATTR-MTM": ["MtM"],
    "ATTR-DESK-RWA": ["Desk Risk-Weighted Assets", "Desk-Level RWA"],
    "ATTR-XVA": ["Valuation Adjustments"],
}

# Explicit completeness overrides for variance-seeded attributes (V1).
_COMPLETENESS_OVERRIDES = {"ATTR-MTM": 61.5, "ATTR-DESK-RWA": 97.2, "ATTR-XVA": 88.0}

# Ordered lineage chain for NSE (upstream from the published attribute).
_NSE_LINEAGE = [
    ("ATTR-NSE", "MadRisk Credit", "REPORTED_IN", "NSE published by MadRisk Credit as counterparty exposure."),
    ("MadRisk Credit", "Netting Engine", "DERIVED_FROM", "Netting agreements and posted collateral applied."),
    ("Netting Engine", "Risk Engine", "DERIVED_FROM", "Stress factors and risk weights applied to gross exposure."),
    ("Risk Engine", "SLAM Feed", "SOURCED_FROM", "Raw trades ingested from the SLAM trade-capture feed."),
]

# ---- Phase 4 (WS2): enriched lineage universe ------------------------------
# New graph node KINDS (Desk, Document, Currency, FxFeed, BusinessLine, Concept, System) and edges
# flow through additive atlas endpoints; the retrieval contracts are unchanged. The FX chain
# branches off the existing Netting Engine so NSE has a ≥4-hop lineage into the FX Rates Feed.
_S17_DESK = "DSK-FX-FLOW"       # the desk that covers the FX rate used in NSE reporting
_S17_DOCUMENT = "DOC-002"       # the runbook that describes the refresh/conversion chain
_FX_FEED_NODE = "FX Rates Feed"

# Confluence-style documents (mirror the S14 work-management docs; kept consistent by id/title).
_DOCUMENTS = [
    ("DOC-001", "ChennAI 2026.05 Release Notes", "Asha Menon",
     "Release notes describing the multi-counterparty NSE comparison and LimMon breach alerts.",
     ["ATTR-NSE", "ATTR-LIMIT-BREACH"]),
    ("DOC-002", "Runbook: credit-risk data refresh", "Ravi Prasad",
     "Runbook for the daily credit-risk refresh: SLAM cut-off, netting run, FX conversion to USD, "
     "and MadRisk publication — the chain behind the reported NSE.",
     ["ATTR-NSE", "Netting Engine", "MadRisk Credit", "FX Conversion"]),
    ("DOC-003", "Known issue: HVAR latency", "Lena Fischer",
     "Documents the ~15 minute HVAR reporting latency and mitigation options.", ["ATTR-HVAR"]),
    ("DOC-004", "MRM sign-off checklist for 2026.06", "Tom Whitfield",
     "Model-risk-management sign-off checklist blocking the 2026.06 release.", ["ATTR-RWA"]),
]


def _enriched_universe(reg: Registry, anchor: str) -> tuple[list[dict], list[dict], dict, dict]:
    """Build the WS2 graph_nodes + graph_edges, plus the S17 and V2 manifest entries."""
    nodes: list[dict] = []
    edges: list[dict] = []

    def node(nid, kind, name, *, aliases=None, definition=None, domain_id=None, owner=None,
             data_quality=None, physical_name=None):
        nodes.append({"node_id": nid, "kind": kind, "name": name, "aliases": aliases or [],
                      "definition": definition, "domain_id": domain_id, "owner": owner,
                      "data_quality": data_quality, "physical_name": physical_name})

    def edge(src, dst, rel, transformation=None, seq=0):
        edges.append({"src": src, "dst": dst, "rel": rel, "transformation": transformation, "seq": seq})

    # Currencies (aliases = code + display name for entity/concept search).
    for c in reg.currencies:
        node(f"CCY-{c['code']}", "Currency", c["display_name"], aliases=[c["code"], c["display_name"]],
             definition=f"{c['display_name']} ({c['code']}) — a booking/settlement currency.",
             owner="Group Treasury", data_quality="COMPLETE")

    # FX feed + FX conversion system, and the FX branch of the NSE lineage (≥4 hops).
    node(_FX_FEED_NODE, "FxFeed", _FX_FEED_NODE, aliases=["FX Feed", "FX Rates", "FX mid-rates"],
         definition="Daily FX mid-rate feed (USD per quote currency) used to convert booking-currency "
                    "exposures to USD for reporting.", owner="Group Treasury", data_quality="COMPLETE")
    node("FX Conversion", "System", "FX Conversion",
         definition="Converts booking-currency exposures to USD using the daily FX mid-rate.",
         owner="Group Treasury")
    edge("Netting Engine", "FX Conversion", "DERIVED_FROM",
         "Booking-currency exposures converted to USD using the daily FX mid-rate.", 4)
    edge("FX Conversion", _FX_FEED_NODE, "SOURCED_FROM",
         "USD-per-currency mid-rates sourced from the FX Rates Feed.", 5)
    # V2: a legacy FX feed left STALE (variance STALE).
    node("FX Rates Feed (Legacy)", "FxFeed", "FX Rates Feed (Legacy)", aliases=["Legacy FX Feed"],
         definition="Retired FX rate feed retained for historical reconciliation.",
         owner="Group Treasury", data_quality="STALE")

    # Business lines + trading desks (desk → business line, desk → the system it books through).
    bl_name = {bl["business_line_id"]: bl["name"] for bl in reg.business_lines}
    for bl in reg.business_lines:
        node(bl["business_line_id"], "BusinessLine", bl["name"], aliases=[bl["business_line_id"]],
             owner="Group Markets")
    desk_heads = ["Nadia Rahman", "Owen Clarke", "Mei Lin", "Carlos Duarte", "Ingrid Bauer",
                  "Sam Okonkwo", "Yuki Tanaka"]
    for i, d in enumerate(reg.desks):
        short = d["desk_id"].replace("DSK-", "")
        node(d["desk_id"], "Desk", d["name"], aliases=[d["desk_id"], short],
             definition=f"{d['name']} — trades under {bl_name.get(d['business_line_id'], d['business_line_id'])}.",
             owner=desk_heads[i % len(desk_heads)])
        edge(d["desk_id"], d["business_line_id"], "USED_IN", "Desk rolls up to its business line.", 0)
        edge(d["desk_id"], "Marina Data", "USED_IN", "Desk books RWA through Marina.", 0)
    node("Marina Data", "System", "Marina Data",
         definition="Market-risk & capital platform (RWA, HVAR, GSST, capital ratios).",
         owner="Group Risk Finance")
    # The S17 desk also uses the FX conversion step (so it "covers" the FX rate).
    edge(_S17_DESK, "FX Conversion", "USED_IN", "Desk relies on FX conversion for USD reporting.", 0)
    # V2: an orphan desk whose domain reference does not resolve (variance ORPHAN_LINEAGE).
    node("DSK-ORPHAN", "Desk", "Decommissioned Prop Desk", aliases=["DSK-ORPHAN"],
         definition="A retired proprietary desk retained only for historical attribution.",
         owner="Group Markets", domain_id="DOM-RETIRED")

    # Documents (mirror S14) → the concepts/systems they describe.
    for did, title, author, body, describes in _DOCUMENTS:
        node(did, "Document", title, aliases=[did, title], definition=body,
             owner=author, data_quality="COMPLETE")
        for target in describes:
            edge(did, target, "USED_IN", f"{title} documents {target}.", 0)
    # V2: a governance document with no recorded owner (variance MISSING_OWNER).
    node("DOC-GOV-900", "Document", "Legacy FX conversion notes", aliases=["DOC-GOV-900"],
         definition="Undocumented legacy notes on FX conversion; ownership unassigned.",
         owner="", data_quality="COMPLETE")

    # Intraday-snapshot + limit-audit concepts attached to their metrics.
    node("CONCEPT-INTRADAY", "Concept", "Intraday Snapshot", aliases=["intraday", "intraday snapshot"],
         definition="Intraday NSE snapshots taken through the day; the final reconciles to the daily close.",
         owner="Group Credit Risk")
    edge("CONCEPT-INTRADAY", "ATTR-NSE", "USED_IN", "Intraday snapshots roll up to the daily NSE.", 0)
    node("CONCEPT-LIMIT-AUDIT", "Concept", "Limit Change Audit", aliases=["limit audit", "limit change audit"],
         definition="Audit history of limit changes (who/when/what), terminating at the current limit.",
         owner="Limit Monitoring (LimMon)")
    edge("CONCEPT-LIMIT-AUDIT", "ATTR-LIMIT-BREACH", "USED_IN", "Audit history supports the breach classification.", 0)

    s17_entry = {
        "scenario_id": "S17",
        "description": "Lineage-grounded context: where the FX rate in NSE reporting comes from, "
                       "and which desk/document cover it.",
        "as_of_date": anchor,
        "expected": {
            "attribute_id": "ATTR-NSE",
            "fx_chain": ["MadRisk Credit", "Netting Engine", "FX Conversion", _FX_FEED_NODE],
            "fx_feed_node": _FX_FEED_NODE,
            "min_depth": 4,
            "owning_desk": {"desk_id": _S17_DESK, "name": next(d["name"] for d in reg.desks
                                                               if d["desk_id"] == _S17_DESK)},
            "related_document": {"doc_id": _S17_DOCUMENT,
                                 "title": next(t for (i, t, *_r) in _DOCUMENTS if i == _S17_DOCUMENT)},
        },
        "invariants": [
            "NSE upstream lineage reaches the FX Rates Feed at depth >= 4",
            "the FX flow desk is linked to FX Conversion",
            "the runbook document describes the conversion chain",
        ],
    }
    v2_entry = {
        "scenario_id": "V2",
        "description": "AI-variance anomalies over the WS2 node types (fx_feed / document / desk).",
        "expected": {
            "anomalies": [
                {"concept_id": "DOC-GOV-900", "kind": "MISSING_OWNER"},
                {"concept_id": "DSK-ORPHAN", "kind": "ORPHAN_LINEAGE", "domain_id": "DOM-RETIRED"},
                {"concept_id": "FX Rates Feed (Legacy)", "kind": "STALE"},
            ],
        },
        "invariants": [
            "the ownerless document is flagged MISSING_OWNER",
            "the orphan desk (unresolved domain) is flagged ORPHAN_LINEAGE",
            "the legacy FX feed (data_quality STALE) is flagged STALE",
        ],
    }
    return nodes, edges, s17_entry, v2_entry


def generate_atlas(
    reg: Registry, anchor: str
) -> tuple[dict, dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    attributes = [
        {"attribute_id": a[0], "name": a[1], "physical_name": a[2], "type": a[3],
         "definition": a[4], "domain_id": a[5], "owner": a[6], "data_quality": a[7],
         "completeness_pct": _COMPLETENESS_OVERRIDES.get(
             a[0], 99.8 if a[7] == "COMPLETE" else (91.0 if a[7] == "PARTIAL" else 84.5)),
         "timeliness": "T+0" if a[7] == "COMPLETE" else "T+1",
         "aliases": _SYNONYMS[a[0]]}
        for a in _ATTRIBUTES
    ]

    mappings: list[dict] = []
    for cp in reg.counterparties:
        for alias in cp.get("aliases", []):
            mappings.append({
                "alias": alias, "counterparty_id": cp["counterparty_id"],
                "display_name": cp["display_name"],
            })

    lineage_edges = [
        {"attribute_id": "ATTR-NSE", "seq": i, "from_node": e[0], "to_node": e[1],
         "relationship": e[2], "transformation": e[3]}
        for i, e in enumerate(_NSE_LINEAGE)
    ]

    graph_nodes, graph_edges, s17_entry, v2_entry = _enriched_universe(reg, anchor)

    artifact = {
        "source_system": "atlas-lineage",
        "anchor_as_of_date": anchor,
        "domains": _DOMAINS,
        "attributes": attributes,
        "entity_mappings": mappings,
        "lineage_edges": lineage_edges,
        # Phase 4 (WS2): the enriched universe (new node/edge types), additive.
        "graph_nodes": graph_nodes,
        "graph_edges": graph_edges,
    }

    s5_entry = {
        "scenario_id": "S5",
        "description": "NSE definition + full lineage chain + correct entity mapping (Goldman→GS_001_NYC).",
        "as_of_date": anchor,
        "expected": {
            "attribute_id": "ATTR-NSE",
            "definition_contains": "Net Stress Exposure",
            "lineage_nodes": ["MadRisk Credit", "Netting Engine", "Risk Engine", "SLAM Feed"],
            "goldman_maps_to": "GS_001_NYC",
        },
        "invariants": [
            "NSE lineage chain has 4 upstream edges ending at SLAM Feed",
            "resolve('Goldman') == GS_001_NYC",
        ],
    }
    f2_entry = {
        "scenario_id": "F2",
        "description": "Ambiguous alias 'Meridian' resolves to ≥2 candidates; never auto-picked.",
        "expected": {
            "alias": "Meridian",
            "candidates": sorted({m["counterparty_id"] for m in mappings
                                  if m["alias"].lower() == "meridian"}),
        },
        "invariants": ["len(candidates) >= 2"],
    }
    f3_entry = {
        "scenario_id": "F3",
        "description": "At least one attribute carries data_quality=STALE.",
        "expected": {"attribute_id": "ATTR-HVAR", "data_quality": "STALE"},
        "invariants": ["ATTR-HVAR.data_quality == STALE"],
    }

    # V1 manifest (Phase 3 WS4): deliberate AI-variance anomaly seeds for Atlatica to flag.
    v1_entry = {
        "scenario_id": "V1",
        "description": "Deliberate metadata anomalies for Atlatica AI Variance detection.",
        "expected": {
            "anomalies": [
                {"attribute_id": "ATTR-HVAR", "kind": "STALE"},
                {"attribute_id": "ATTR-MTM", "kind": "LOW_COMPLETENESS",
                 "completeness_pct": _COMPLETENESS_OVERRIDES["ATTR-MTM"]},
                {"attribute_id": "ATTR-DESK-RWA", "kind": "MISSING_OWNER"},
                {"attribute_id": "ATTR-XVA", "kind": "ORPHAN_LINEAGE", "domain_id": "DOM-RETIRED"},
            ],
        },
        "invariants": [
            "ATTR-MTM completeness_pct < 90",
            "ATTR-DESK-RWA owner is empty",
            "ATTR-XVA domain_id does not resolve to a catalogued domain",
        ],
    }
    return artifact, s5_entry, f2_entry, f3_entry, v1_entry, s17_entry, v2_entry
