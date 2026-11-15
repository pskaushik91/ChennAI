"""Registry loader + alias resolution + ID-format validators.

The registry is the referential backbone: every cross-system record must use these IDs.
Name resolution returns one of: resolved (single id), ambiguous (>=2 candidates,
never auto-picked), or not-found. `lookup_keys` is the one statement of which strings identify a
counterparty; Atlatica retrieval matches against the same function (P79).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

REGISTRY_PATH = Path(__file__).resolve().parent / "registry.json"

# ID-format patterns (documented, reused by contracts/tests).
COUNTERPARTY_ID_RE = re.compile(r"^[A-Z0-9]{2,8}_\d{3}_[A-Z]{2,3}$")
PRODUCT_ID_RE = re.compile(r"^PRD-[A-Z]+$")
SCENARIO_ID_RE = re.compile(r"^SCN-[A-Z0-9\-]+$")
PORTFOLIO_ID_RE = re.compile(r"^PF-\d{2}$")

# The atlas-lineage attribute a lineage question anchors on when retrieval names none: the reported
# metric, NSE. data/seeds/gen_atlas.py creates the attribute; every reader OUTSIDE data/ (the
# orchestrator's lineage path, Atlatica's ingestion check) takes the ID from here (BUG-6, T5.3).
_DEFAULT_LINEAGE_ANCHOR = "ATTR-NSE"


def default_lineage_anchor() -> str:
    """The canonical attribute ID of the reported metric (NSE)."""
    return _DEFAULT_LINEAGE_ANCHOR


# Every fictional display name ends in this marker (build.py). It labels the data as invented; it
# is not part of the name a user types, so resolution matches with and without it (P79).
_DEMO_MARKER_RE = re.compile(r"\s*\(demo\)\s*$", re.IGNORECASE)


def normalize_name(text: str) -> str:
    """Case- and whitespace-insensitive form used to compare names."""
    return re.sub(r"\s+", " ", text).strip().lower()


def lookup_keys(counterparty_id: str, display_name: str, aliases: Iterable[str]) -> frozenset[str]:
    """Every normalized string that identifies one counterparty (P79).

    The ONE statement of what resolves to an entity: its ID, its display name and each alias —
    every one of them with and without a trailing "(demo)" marker. The registry resolver and
    Atlatica retrieval both match against it, which is what makes the two resolution paths agree
    (P21) by construction.
    """
    names = (counterparty_id, display_name, *aliases)
    keys = {normalize_name(form) for name in names for form in (name, _DEMO_MARKER_RE.sub("", name))}
    return frozenset(keys - {""})


@dataclass
class Resolution:
    """Result of resolving a business name/alias to a canonical counterparty."""

    status: str  # "resolved" | "ambiguous" | "not_found"
    counterparty_id: Optional[str] = None
    candidates: Optional[list[str]] = None


class Registry:
    """In-memory view over registry.json with lookup and validation helpers."""

    def __init__(self, data: dict) -> None:
        self._data = data
        self.anchor_as_of_date: str = data["anchor_as_of_date"]
        self.counterparties: list[dict] = data["counterparties"]
        self.currencies: list[dict] = data.get("currencies", [])
        self.products: list[dict] = data["products"]
        self.scenarios: list[dict] = data["scenarios"]
        self.portfolios: list[dict] = data["portfolios"]
        self.business_lines: list[dict] = data["business_lines"]
        self.desks: list[dict] = data.get("desks", [])
        self.source_systems: list[dict] = data["source_systems"]
        self.calendar: dict = data["calendar"]
        # Month-end reporting snapshots + the anchor (P41). Every date-stamped system carries
        # data on all of these, so a comparison across any pair reconciles cross-system.
        self.snapshot_dates: list[str] = self.calendar.get("snapshot_dates", [self.anchor_as_of_date])

        self._by_id = {cp["counterparty_id"]: cp for cp in self.counterparties}
        # lookup key (normalized id / display name / alias) -> counterparty ids, in registry order
        self._alias_map: dict[str, list[str]] = {}
        for cp in self.counterparties:
            for key in lookup_keys(cp["counterparty_id"], cp["display_name"], cp.get("aliases", [])):
                self._alias_map.setdefault(key, []).append(cp["counterparty_id"])

    # ---- lookup ----
    def counterparty(self, counterparty_id: str) -> Optional[dict]:
        return self._by_id.get(counterparty_id)

    def display_name(self, counterparty_id: str) -> Optional[str]:
        cp = self._by_id.get(counterparty_id)
        return cp["display_name"] if cp else None

    def booking_currency(self, counterparty_id: str) -> str:
        """Booking currency for a counterparty (default USD)."""
        cp = self._by_id.get(counterparty_id)
        return (cp or {}).get("booking_currency", "USD")

    def minor_units(self, currency_code: str) -> int:
        for c in self.currencies:
            if c["code"] == currency_code:
                return c["minor_units"]
        return 2

    def resolve(self, name_or_id: str) -> Resolution:
        """Resolve a canonical ID, a display name or a business alias to a counterparty.

        Exact ID match wins; otherwise the name is matched against every counterparty's
        ``lookup_keys``. Two or more candidates -> ambiguous (never auto-resolved).
        """
        if name_or_id in self._by_id:
            return Resolution(status="resolved", counterparty_id=name_or_id)
        ids = self._alias_map.get(normalize_name(name_or_id))
        if not ids:
            return Resolution(status="not_found")
        if len(ids) == 1:
            return Resolution(status="resolved", counterparty_id=ids[0])
        return Resolution(status="ambiguous", candidates=sorted(ids))

    # ---- validation ----
    def validate(self) -> None:
        """Raise ValueError on any structural or ID-format problem."""
        n = len(self.counterparties)
        if not (25 <= n <= 40):
            raise ValueError(f"counterparty count {n} out of spec band 25-40")
        for cp in self.counterparties:
            cid = cp["counterparty_id"]
            if not COUNTERPARTY_ID_RE.match(cid):
                raise ValueError(f"bad counterparty_id format: {cid}")
            le = cp.get("legal_entities", [])
            if not (2 <= len(le) <= 5):
                raise ValueError(f"{cid} has {len(le)} legal entities (need 2-5)")
        for p in self.products:
            if not PRODUCT_ID_RE.match(p["product_id"]):
                raise ValueError(f"bad product_id: {p['product_id']}")
        for s in self.scenarios:
            if not SCENARIO_ID_RE.match(s["scenario_id"]):
                raise ValueError(f"bad scenario_id: {s['scenario_id']}")
        if not (8 <= len(self.scenarios) <= 12):
            raise ValueError(f"scenario count {len(self.scenarios)} out of band 8-12")
        quarters = self.calendar.get("quarters", [])
        if not (4 <= len(quarters) <= 6):
            raise ValueError(f"quarter count {len(quarters)} out of band 4-6")
        # Snapshot dates must be real daily dates, ordered, and end at the anchor (P41) —
        # otherwise a cross-system comparison would silently resolve to different days.
        daily = set(self.calendar.get("daily_dates", []))
        snapshots = self.snapshot_dates
        if len(snapshots) < 3:
            raise ValueError(f"need >= 3 snapshot dates for trend questions, got {len(snapshots)}")
        if snapshots != sorted(snapshots):
            raise ValueError(f"snapshot dates must be ascending: {snapshots}")
        if snapshots[-1] != self.anchor_as_of_date:
            raise ValueError(f"last snapshot {snapshots[-1]} must be the anchor {self.anchor_as_of_date}")
        outside = [d for d in snapshots if d not in daily]
        if outside:
            raise ValueError(f"snapshot dates absent from the daily calendar: {outside}")
        # Every desk must reference a real business line (Phase 3 desk-level RWA).
        bl_ids = {bl["business_line_id"] for bl in self.business_lines}
        for d in self.desks:
            if d["business_line_id"] not in bl_ids:
                raise ValueError(f"desk {d['desk_id']} references unknown business line")
        # There must be at least one deliberately ambiguous alias.
        if not any(len(ids) >= 2 for ids in self._alias_map.values()):
            raise ValueError("registry has no ambiguous alias (F2 requires one)")


def load_registry(path: Optional[Path] = None) -> Registry:
    """Load and validate the registry from registry.json."""
    p = path or REGISTRY_PATH
    if not p.exists():
        raise FileNotFoundError(
            f"registry.json not found at {p}. Run `python -m data.canonical.build` first."
        )
    reg = Registry(json.loads(p.read_text()))
    reg.validate()
    return reg
