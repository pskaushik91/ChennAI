"""Shared seed-generation helpers (deterministic rounding, anchor facts, trend trajectories)."""

from __future__ import annotations

from dataclasses import dataclass

# ---- Behaviour archetypes (decision P41) -----------------------------------
# Real portfolios do not all move the same way, so each counterparty follows one of these
# shapes rather than a single shared drift model. Offsets are added to the counterparty's
# anchor-date utilization to give its target at each snapshot date (oldest first; the last
# offset is always 0.0 because the anchor target is the anchor value). ``noise`` is the
# per-day jitter amplitude applied only BETWEEN snapshot dates — snapshots land exactly on
# target so month-over-month arithmetic and cross-system reconciliation stay clean.
ARCHETYPES: dict[str, dict] = {
    # Flat and unremarkable — the majority of a real book.
    "STABLE":        {"offsets": (-0.010, -0.005, 0.005, 0.0), "noise": 0.008},
    # Steady rise into a higher band.
    "CLIMB":         {"offsets": (-0.090, -0.060, -0.020, 0.0), "noise": 0.012},
    # Accelerating rise — most of the move lands in the final month.
    "DETERIORATE":   {"offsets": (-0.120, -0.090, -0.030, 0.0), "noise": 0.015},
    # Came down after a peak (remediation, collateral posted, positions unwound).
    "IMPROVE":       {"offsets": (0.100, 0.070, 0.030, 0.0), "noise": 0.012},
    # Choppy with no net direction.
    "VOLATILE":      {"offsets": (0.060, -0.050, 0.040, 0.0), "noise": 0.035},
    # One-off mid-window event that reverted.
    "SPIKE_RECOVER": {"offsets": (-0.020, 0.120, 0.010, 0.0), "noise": 0.015},
    # Flat, then a discrete step (a new facility drawn).
    "STEP":          {"offsets": (-0.100, -0.100, 0.0, 0.0), "noise": 0.010},
}

# Realistic mix: most names are unremarkable, a few tell a story.
ARCHETYPE_POOL = (
    ["STABLE"] * 5 + ["CLIMB"] * 2 + ["IMPROVE"] * 2 + ["VOLATILE"] * 2
    + ["SPIKE_RECOVER"] + ["STEP"] + ["DETERIORATE"]
)

_UTIL_FLOOR, _UTIL_CEILING = 0.05, 0.99


def snapshot_targets(anchor_util: float, archetype: str) -> list[float]:
    """Utilization targets at each snapshot date for a counterparty's archetype."""
    offsets = ARCHETYPES[archetype]["offsets"]
    return [min(_UTIL_CEILING, max(_UTIL_FLOOR, anchor_util + o)) for o in offsets]


def utilization_path(
    dates: list[str], snapshots: list[str], targets: list[float], archetype: str, noise_for
) -> dict[str, float]:
    """Interpolate a daily utilization series that passes exactly through the snapshot targets.

    ``noise_for(date)`` supplies a deterministic jitter in [-1, 1] for one day; it is scaled by
    the archetype's amplitude and applied only between snapshots. Days before the first snapshot
    extrapolate the opening trend backwards (damped) so the series has a natural lead-in rather
    than starting on a flat shelf.
    """
    amp = ARCHETYPES[archetype]["noise"]
    # Knots: a synthetic lead-in point at the first daily date, then every snapshot.
    lead_value = min(_UTIL_CEILING, max(_UTIL_FLOOR, targets[0] - 0.5 * (targets[1] - targets[0])))
    knots: list[tuple[str, float]] = []
    if dates[0] < snapshots[0]:
        knots.append((dates[0], lead_value))
    # strict: one target per snapshot is a seed invariant (ARCHETYPES offsets are sized to
    # SNAPSHOT_DATES). A mismatch must fail generation loudly, not silently drop a snapshot.
    knots.extend(zip(snapshots, targets, strict=True))

    index = {d: i for i, d in enumerate(dates)}
    out: dict[str, float] = {}
    exact = set(snapshots)
    for d in dates:
        if d in exact:
            out[d] = targets[snapshots.index(d)]
            continue
        # Locate the bracketing knots for this day.
        left, right = knots[0], knots[-1]
        for i in range(len(knots) - 1):
            if knots[i][0] <= d <= knots[i + 1][0]:
                left, right = knots[i], knots[i + 1]
                break
        span = index[right[0]] - index[left[0]]
        frac = (index[d] - index[left[0]]) / span if span else 0.0
        base = left[1] + (right[1] - left[1]) * frac
        value = base + amp * noise_for(d)
        out[d] = min(_UTIL_CEILING, max(_UTIL_FLOOR, round(value, 4)))
    return out


def round_millions(x: float) -> float:
    return float(round(x / 1_000_000.0) * 1_000_000)


def to_native(usd_base: float, rate: float, minor_units: int) -> tuple[float, float]:
    """Convert a USD amount to a native amount + the EXACT USD it reconstructs (Phase 4 WS1).

    Returns ``(native, usd)`` where ``usd == round(native * rate, 2)`` holds exactly (no read-time
    float drift). For USD (rate 1.0) this is a no-op on whole-dollar figures. ``native`` is rounded
    to the currency's minor units.
    """
    native = round(usd_base / rate, minor_units)
    usd = round(native * rate, 2)
    return native, usd


@dataclass
class AnchorFact:
    """One counterparty's madrisk facts at ONE snapshot date, reused to reconcile other systems.

    Named "anchor" for history: since P41 there is one of these per snapshot date, keyed in
    ``facts_by_date``. ``prior_utilization_pct`` is the utilization at the PREVIOUS snapshot
    date (the anchor's prior is 2026-06-30), which is what movement questions compare against.
    """

    counterparty_id: str
    display_name: str
    entity_type: str
    nse_usd: float
    limit_usd: float
    utilization_pct: float
    collateral_usd: float
    prior_utilization_pct: float
    as_of_date: str = ""
    archetype: str = "STABLE"
    # Phase 4 (WS1): anchor-date booking currency + native twins + FX provenance (USD/None for USD).
    currency: str = "USD"
    nse_native: float | None = None
    limit_native: float | None = None
    fx_rate_used: float | None = None
    fx_as_of: str | None = None
    minor_units: int = 2
