"""LimMon seed generation: entity » sub-entity » product limit hierarchy.

Entity-level limits reconcile to madrisk (limit = madrisk limit, utilized = madrisk NSE) —
except the single deliberate F5 conflict counterparty. S2 seeds ≥1 HARD product breach while
the entity is unbreached, plus ≥1 SOFT breach elsewhere. Severity is a stored classification.

Phase 3 (WS4): limit `status` (ACTIVE | TEMPORARY | PENDING_APPROVAL) — a TEMPORARY uplift
on the S2 hard-breach product (classified against its own temporary amount) and a
PENDING_APPROVAL entity increase — plus a **limit-change audit history** whose chains link
(prior → new) and terminate at the currently stored amount (S12).
"""

from __future__ import annotations

from typing import Any

from data.canonical.loader import Registry

from .common import AnchorFact, round_millions, to_native

_AUTHORITIES = ["Credit Committee", "Group Risk", "Regional Credit Authority", "Board Risk Committee"]
_EXPIRY = "2026-12-31"

# S2 / F5 designated counterparties.
_HARD_BREACH_CP = "DB_002_FRA"      # FX Derivatives product HARD breach; entity unbreached (S2)
_SOFT_BREACH_CP = "JPM_004_NYC"     # Fixed Income product SOFT breach (S2)
_CONFLICT_CP = "COR_018_LON"        # entity utilized deliberately conflicts with madrisk NSE (F5)

# Phase 3 (WS4) designated counterparties.
_PENDING_CP = "CITI_009_NYC"        # PENDING_APPROVAL entity-limit increase (S12)

_SUB_PRODUCTS = [("PRD-FXD", "FX Derivatives"), ("PRD-BND", "Fixed Income")]


def _fx_pass(limits: list[dict], anchor_facts: dict[str, AnchorFact]) -> None:
    """Phase 4 (WS1): add booking-currency + native twins + FX provenance to every limit row.

    Non-USD rows are re-expressed in native (limit/utilized) at the counterparty's anchor rate so
    ``usd == round(native * rate, 2)`` holds exactly; utilization_pct + breach_status are recomputed
    from the (possibly nudged) USD figures. USD rows get currency=USD and null natives. Runs before
    audit-chain + manifest construction so those read the final stored figures.
    """
    for row in limits:
        fact = anchor_facts[row["counterparty_id"]]
        if fact.currency == "USD":
            row.update(currency="USD", limit_native=None, utilized_native=None,
                       fx_rate_used=None, fx_as_of=None)
            continue
        rate, minor = fact.fx_rate_used, fact.minor_units
        limit_native, limit_usd = to_native(row["limit_usd"], rate, minor)
        util_native, utilized_usd = to_native(row["utilized_usd"], rate, minor)
        row["limit_usd"], row["utilized_usd"] = limit_usd, utilized_usd
        row["utilization_pct"] = round(utilized_usd / limit_usd * 100.0, 4) if limit_usd else 0.0
        row["breach_status"] = _severity(utilized_usd, limit_usd)
        row.update(currency=fact.currency, limit_native=limit_native, utilized_native=util_native,
                   fx_rate_used=rate, fx_as_of=fact.fx_as_of)


def _severity(utilized: float, limit: float) -> str:
    if limit <= 0:
        return "NONE"
    r = utilized / limit
    if r <= 0.85:
        return "NONE"
    if r <= 1.0:
        return "WARNING"
    if r <= 1.10:
        return "BREACH"
    return "CRITICAL"


def _limits_for_date(
    reg: Registry, facts: dict[str, AnchorFact], as_of: str, breach_factor: float,
    soft_breach_factor: float,
) -> list[dict]:
    """Build the full limit hierarchy for ONE as-of date.

    Granted limits are constant across dates (madrisk holds them constant too), so utilization
    moves only because exposure moved. ``breach_factor`` / ``soft_breach_factor`` drive the S2
    product sub-limits so those breaches *emerge* over the window rather than appearing from
    nowhere at the anchor.
    """
    limits: list[dict] = []

    for idx, cp in enumerate(reg.counterparties):
        cid = cp["counterparty_id"]
        fact = facts[cid]
        auth = _AUTHORITIES[idx % len(_AUTHORITIES)]
        legal_entities = cp.get("legal_entities", [])[:2] or [
            {"legal_entity_id": f"{cid}-LE1", "display_name": cp["display_name"]}
        ]

        # The granted limit is the madrisk limit (constant across dates, as madrisk holds it);
        # utilization is the madrisk NSE at THIS date, so the pair reconciles per snapshot and
        # the utilization trend is driven by exposure moving, not by the denominator shifting.
        entity_limit = fact.limit_usd
        entity_utilized = fact.nse_usd
        if cid == _CONFLICT_CP:
            # F5: deliberate conflict for the same 'current exposure' fact vs madrisk.
            entity_utilized = round_millions(fact.nse_usd * 1.15)

        entity_limit_id = f"LMS-{cid}-ENT"
        limits.append({
            "limit_id": entity_limit_id, "level": "ENTITY", "parent_id": None,
            "counterparty_id": cid, "display_name": fact.display_name, "legal_entity_id": None, "product_id": None,
            "label": f"{fact.display_name} — Entity limit",
            "limit_usd": entity_limit, "utilized_usd": entity_utilized,
            "utilization_pct": round(entity_utilized / entity_limit * 100.0, 4),
            "limit_type": "HARD", "breach_status": _severity(entity_utilized, entity_limit),
            "expiry_date": _EXPIRY, "approving_authority": auth, "status": "ACTIVE",
            "as_of_date": as_of,
        })

        # Sub-entity limits split the entity limit (0.6 / 0.4), utilization varied but ≤ limit.
        splits = [0.6, 0.4][: len(legal_entities)]
        for j, le in enumerate(legal_entities):
            w = splits[j] if j < len(splits) else 0.4 / max(1, len(legal_entities) - len(splits))
            sub_limit = round_millions(entity_limit * w)
            sub_util = round_millions(min(sub_limit * 0.9, entity_utilized * w))
            sub_id = f"LMS-{cid}-{le['legal_entity_id']}"
            limits.append({
                "limit_id": sub_id, "level": "SUB_ENTITY", "parent_id": entity_limit_id,
                "counterparty_id": cid, "display_name": fact.display_name, "legal_entity_id": le["legal_entity_id"], "product_id": None,
                "label": f"{le['display_name']} — Sub-entity limit",
                "limit_usd": sub_limit, "utilized_usd": sub_util,
                "utilization_pct": round(sub_util / sub_limit * 100.0, 4) if sub_limit else 0.0,
                "limit_type": "HARD", "breach_status": _severity(sub_util, sub_limit),
                "expiry_date": _EXPIRY, "approving_authority": auth, "status": "ACTIVE",
                "as_of_date": as_of,
            })

            # Product limits under the FIRST sub-entity only (keeps volume ~100+, not thousands).
            if j == 0:
                for k, (pid, pname) in enumerate(_SUB_PRODUCTS):
                    prod_limit = round_millions(sub_limit * (0.5 if k == 0 else 0.35))
                    utilized = round_millions(prod_limit * (0.55 + 0.1 * k))
                    limit_type = "HARD"
                    # S2/S19 deliberate breaches — the factor is date-driven so the breach
                    # builds across the snapshots (clean at 04-30, over the line by 06-30).
                    if cid == _HARD_BREACH_CP and pid == "PRD-FXD":
                        utilized = round_millions(prod_limit * breach_factor)
                    elif cid == _SOFT_BREACH_CP and pid == "PRD-BND":
                        limit_type = "SOFT"
                        utilized = round_millions(prod_limit * soft_breach_factor)
                    limits.append({
                        "limit_id": f"LMS-{cid}-{le['legal_entity_id']}-{pid}", "level": "PRODUCT",
                        "parent_id": sub_id, "counterparty_id": cid, "display_name": fact.display_name,
                        "legal_entity_id": le["legal_entity_id"], "product_id": pid,
                        "label": f"{pname} sub-limit",
                        "limit_usd": prod_limit, "utilized_usd": utilized,
                        "utilization_pct": round(utilized / prod_limit * 100.0, 4) if prod_limit else 0.0,
                        "limit_type": limit_type, "breach_status": _severity(utilized, prod_limit),
                        "expiry_date": _EXPIRY, "approving_authority": auth, "status": "ACTIVE",
                        "as_of_date": as_of,
                    })

    # ---- Phase 3 (WS4): temporary / pending limits -------------------------
    # TEMPORARY uplift on the S2 hard-breach product: a separate limit row with a higher
    # temporary amount, classified against its OWN amount (breach clears under the uplift),
    # while the base ACTIVE row keeps its stored BREACH — S2 behaviour unchanged.
    hard_prod = next(r for r in limits if r["counterparty_id"] == _HARD_BREACH_CP
                     and r["level"] == "PRODUCT" and r["product_id"] == "PRD-FXD")
    temp_limit_usd = round_millions(hard_prod["limit_usd"] * 1.25)
    temp_id = f"{hard_prod['limit_id']}-TEMP"
    limits.append({
        **hard_prod,
        "limit_id": temp_id, "parent_id": hard_prod["parent_id"],
        "label": f"{hard_prod['label']} (temporary uplift)",
        "limit_usd": temp_limit_usd,
        "utilization_pct": round(hard_prod["utilized_usd"] / temp_limit_usd * 100.0, 4),
        "breach_status": _severity(hard_prod["utilized_usd"], temp_limit_usd),
        "expiry_date": "2026-09-30", "status": "TEMPORARY", "as_of_date": as_of,
    })

    # PENDING_APPROVAL entity-limit increase for a healthy counterparty.
    pending_base = next(r for r in limits if r["counterparty_id"] == _PENDING_CP
                        and r["level"] == "ENTITY")
    pending_limit_usd = round_millions(pending_base["limit_usd"] * 1.20)
    pending_id = f"{pending_base['limit_id']}-PEND"
    limits.append({
        **pending_base,
        "limit_id": pending_id,
        "label": f"{pending_base['label']} (proposed increase, pending approval)",
        "limit_usd": pending_limit_usd,
        "utilization_pct": round(pending_base["utilized_usd"] / pending_limit_usd * 100.0, 4),
        "breach_status": _severity(pending_base["utilized_usd"], pending_limit_usd),
        "approving_authority": "Board Risk Committee", "status": "PENDING_APPROVAL",
        "as_of_date": as_of,
    })

    # ---- Phase 4 (WS1): currency + native twins + FX provenance ------------
    # Runs before the audit chains + manifest so they read the final stored figures.
    _fx_pass(limits, facts)
    return limits


# S2/S19 (P41): the hard breach builds across the snapshots — comfortably inside the limit at
# the first month-end, into the warning band, then over the line. The soft breach appears only
# in the final month. Both are still breaches at the anchor, so S2 is unchanged.
_HARD_BREACH_FACTORS = {0: 0.82, 1: 0.94, 2: 1.01, 3: 1.03}
_SOFT_BREACH_FACTORS = {0: 0.80, 1: 0.88, 2: 0.97, 3: 1.02}


def generate_limmon(
    reg: Registry, facts_by_date: dict[str, dict[str, AnchorFact]], snapshots: list[str]
) -> tuple[dict, dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    anchor = snapshots[-1]
    anchor_facts = facts_by_date[anchor]
    limits: list[dict] = []
    for i, d in enumerate(snapshots):
        limits.extend(_limits_for_date(
            reg, facts_by_date[d], d,
            breach_factor=_HARD_BREACH_FACTORS.get(i, 1.03),
            soft_breach_factor=_SOFT_BREACH_FACTORS.get(i, 1.02),
        ))

    # Rows the manifest + audit chains describe are the CURRENT (anchor-date) ones.
    at_anchor = [r for r in limits if r["as_of_date"] == anchor]
    hard_prod = next(r for r in at_anchor if r["counterparty_id"] == _HARD_BREACH_CP
                     and r["level"] == "PRODUCT" and r["product_id"] == "PRD-FXD"
                     and r["status"] == "ACTIVE")
    temp_id = f"{hard_prod['limit_id']}-TEMP"
    pending_base = next(r for r in at_anchor if r["counterparty_id"] == _PENDING_CP
                        and r["level"] == "ENTITY" and r["status"] == "ACTIVE")
    pending_id = f"{pending_base['limit_id']}-PEND"

    # ---- Phase 3 (WS4): limit-change audit history -------------------------
    # Chains link (prior -> new) and terminate at the currently stored amount.
    limit_changes: list[dict] = []

    def _audit_chain(limit_row: dict, steps: list[tuple[str, str, float, str]]) -> None:
        """steps: (changed_at, changed_by, prior_value, reason); new values interpolate to current."""
        final = limit_row["limit_usd"]
        values = [s[2] for s in steps] + [final]
        for i, (changed_at, changed_by, _, reason) in enumerate(steps):
            limit_changes.append({
                "change_id": f"CHG-{limit_row['limit_id']}-{i + 1:02d}",
                "limit_id": limit_row["limit_id"],
                "counterparty_id": limit_row["counterparty_id"],
                "changed_at": changed_at, "changed_by": changed_by,
                "field": "limit_usd",
                "prior_value": values[i], "new_value": values[i + 1],
                "reason": reason,
            })

    gs_entity = next(r for r in at_anchor if r["counterparty_id"] == "GS_001_NYC"
                     and r["level"] == "ENTITY")
    _audit_chain(gs_entity, [
        ("2026-02-14", "Credit Committee", round_millions(gs_entity["limit_usd"] * 0.75),
         "Annual review: limit increased in line with trading growth."),
        ("2026-05-20", "Group Risk", round_millions(gs_entity["limit_usd"] * 0.90),
         "Interim uplift approved after collateral agreement upgrade."),
    ])
    db_entity = next(r for r in at_anchor if r["counterparty_id"] == _HARD_BREACH_CP
                     and r["level"] == "ENTITY")
    _audit_chain(db_entity, [
        ("2026-04-02", "Regional Credit Authority", round_millions(db_entity["limit_usd"] * 0.85),
         "Annual review: limit re-baselined."),
    ])
    _audit_chain(next(r for r in at_anchor if r["limit_id"] == temp_id), [
        ("2026-06-25", "Credit Committee", hard_prod["limit_usd"],
         "Temporary uplift granted pending remediation of the FX Derivatives breach."),
    ])

    artifact = {
        "source_system": "lms",
        "anchor_as_of_date": anchor,
        "snapshot_dates": snapshots,
        "limits": limits,
        "limit_changes": limit_changes,
    }

    # S2 manifest entry from the generated hard-breach + soft-breach product limits (anchor).
    hard = next(r for r in at_anchor if r["counterparty_id"] == _HARD_BREACH_CP
                and r["level"] == "PRODUCT" and r["product_id"] == "PRD-FXD"
                and r["status"] == "ACTIVE")
    soft = next(r for r in at_anchor if r["counterparty_id"] == _SOFT_BREACH_CP
                and r["level"] == "PRODUCT" and r["product_id"] == "PRD-BND")
    hard_entity = next(r for r in at_anchor if r["counterparty_id"] == _HARD_BREACH_CP
                       and r["level"] == "ENTITY")
    s2_entry = {
        "scenario_id": "S2",
        "description": "Product sub-limit in HARD breach while the entity-level limit is unbreached; ≥1 soft breach.",
        "counterparty_id": _HARD_BREACH_CP,
        "as_of_date": anchor,
        "expected": {
            "hard_breach": {
                "limit_id": hard["limit_id"], "product_id": "PRD-FXD",
                "limit_usd": hard["limit_usd"], "utilized_usd": hard["utilized_usd"],
                "breach_status": hard["breach_status"], "limit_type": "HARD",
                "over_limit_usd": round(hard["utilized_usd"] - hard["limit_usd"], 2),
            },
            "entity_unbreached": {
                "limit_id": hard_entity["limit_id"], "breach_status": hard_entity["breach_status"],
            },
            "soft_breach": {
                "counterparty_id": _SOFT_BREACH_CP, "limit_id": soft["limit_id"],
                "limit_type": "SOFT", "breach_status": soft["breach_status"],
            },
        },
        "invariants": [
            "hard breach: utilized_usd > limit_usd and limit_type == HARD",
            "entity_unbreached: breach_status in {NONE, WARNING}",
            "soft breach present with limit_type == SOFT",
        ],
    }

    # F5 conflict marker.
    conflict_entity = next(r for r in at_anchor if r["counterparty_id"] == _CONFLICT_CP
                           and r["level"] == "ENTITY")
    f5_entry = {
        "scenario_id": "F5",
        "description": "Deliberate cross-system conflict: same counterparty 'current exposure' differs (madrisk vs LimMon).",
        "counterparty_id": _CONFLICT_CP,
        "as_of_date": anchor,
        "intentional_conflict": True,
        "expected": {
            "madrisk_nse_usd": anchor_facts[_CONFLICT_CP].nse_usd,
            "lms_utilized_usd": conflict_entity["utilized_usd"],
        },
        "invariants": ["madrisk_nse_usd != lms_utilized_usd (intentional)"],
    }

    # S12 manifest (Phase 3 WS4): temporary/pending states + audit-chain integrity.
    temp_row = next(r for r in at_anchor if r["limit_id"] == temp_id)
    pending_row = next(r for r in at_anchor if r["limit_id"] == pending_id)
    gs_chain = [c for c in limit_changes if c["limit_id"] == gs_entity["limit_id"]]
    s12_entry = {
        "scenario_id": "S12",
        "description": "Temporary + pending-approval limit states and a linked limit-change audit history.",
        "counterparty_id": _HARD_BREACH_CP,
        "as_of_date": anchor,
        "expected": {
            "temporary": {
                "limit_id": temp_id, "status": "TEMPORARY",
                "limit_usd": temp_row["limit_usd"], "breach_status": temp_row["breach_status"],
                "base_limit_id": hard_prod["limit_id"], "base_breach_status": hard_prod["breach_status"],
            },
            "pending": {
                "limit_id": pending_id, "counterparty_id": _PENDING_CP,
                "status": "PENDING_APPROVAL", "limit_usd": pending_row["limit_usd"],
            },
            "audit": {
                "limit_id": gs_entity["limit_id"], "changes": len(gs_chain),
                "final_value": gs_chain[-1]["new_value"],
                "current_limit_usd": gs_entity["limit_usd"],
            },
        },
        "invariants": [
            "temporary uplift classified against its own amount (breach clears); base row keeps BREACH",
            "audit chain links: change[i].new_value == change[i+1].prior_value",
            "audit chain terminates at the currently stored limit_usd",
        ],
    }

    # ---- S19 (P41): breach emergence across the snapshot dates ---------------
    # The same product sub-limit, tracked month by month: clean → warning → breach.
    s19_points = [
        {
            "as_of_date": r["as_of_date"],
            "limit_usd": r["limit_usd"],
            "utilized_usd": r["utilized_usd"],
            "utilization_pct": r["utilization_pct"],
            "breach_status": r["breach_status"],
        }
        for d in snapshots
        for r in [next(x for x in limits if x["limit_id"] == hard["limit_id"]
                       and x["as_of_date"] == d and x["status"] == "ACTIVE")]
    ]
    s19_entry = {
        "scenario_id": "S19",
        "description": "Limit-breach emergence: a product sub-limit moves from clean to breached across the snapshots.",
        "counterparty_id": _HARD_BREACH_CP,
        "as_of_date": anchor,
        "prior_as_of_date": snapshots[-2],
        "expected": {
            "limit_id": hard["limit_id"],
            "product_id": "PRD-FXD",
            "limit_type": "HARD",
            "snapshot_dates": snapshots,
            "points": s19_points,
        },
        "invariants": [
            "a limit record exists at every snapshot date for this limit_id",
            "utilization_pct rises monotonically across the snapshot dates",
            "the first snapshot is not breached and the anchor is BREACH",
            "breach_status is code-computed from utilized_usd vs limit_usd, never narrated",
        ],
    }
    return artifact, s2_entry, f5_entry, s12_entry, s19_entry
