"""Phase 4 (WS1): deterministic daily FX mid-rate series per quote currency vs USD.

Rate convention: ``rate`` is USD per 1 unit of the quote currency, so ``usd = native * rate``.
The walk is a smooth deterministic function of the integer day offset from the anchor (plus a
per-currency phase seeded from the code), so regeneration is byte-identical (P32). EUR carries a
mild upward trend toward the anchor so the S16 FX-driven crossing has a usable date pair.

USD stays the base/reporting/threshold currency; this module only supplies the conversion series.
"""

from __future__ import annotations

import math
from datetime import date

from data.canonical.loader import Registry

# Per-currency walk parameters: (base rate at anchor, linear trend per day, sinusoid amplitude,
# sinusoid period days). Trend is applied as base*(1 + trend*day_offset), where day_offset is
# negative in the past — a positive trend therefore means the currency strengthens toward the
# anchor. Rates are rounded to 6 dp. Values are plausible-but-fictional.
_WALK = {
    "EUR": (1.0850, 0.00062, 0.015, 9),   # mild upward trend → enables the S16 crossing
    "GBP": (1.2700, -0.00018, 0.012, 11),
    "JPY": (0.006700, 0.00004, 0.010, 13),
    "SGD": (0.7420, 0.00009, 0.008, 7),
}

_QUARTER_END = {
    "2025-Q1": "2025-03-31", "2025-Q2": "2025-06-30", "2025-Q3": "2025-09-30",
    "2025-Q4": "2025-12-31", "2026-Q1": "2026-03-31", "2026-Q2": "2026-06-30",
}


def _phase(code: str) -> int:
    return sum(ord(ch) for ch in code) % 17


def _rate(code: str, anchor: date, on: date) -> float:
    base, trend, amp, period = _WALK[code]
    day_offset = (on - anchor).days
    seasonal = amp * math.sin((day_offset + _phase(code)) / period)
    return round(base * (1.0 + trend * day_offset + seasonal), 6)


class FxSeries:
    """In-memory FX lookup with latest-on-or-before as-of semantics (P20)."""

    def __init__(self, rates: list[dict], base: str = "USD") -> None:
        self.base = base
        self._by_ccy: dict[str, list[tuple[str, float]]] = {}
        for r in rates:
            self._by_ccy.setdefault(r["quote_currency"], []).append((r["as_of_date"], r["rate"]))
        for ccy in self._by_ccy:
            self._by_ccy[ccy].sort()

    def rate(self, currency: str, as_of_date: str) -> float | None:
        """USD per 1 unit of ``currency`` at ``as_of_date`` (exact date if present, else the
        latest on or before). USD returns 1.0; unknown currency/too-early date returns None."""
        if currency == self.base:
            return 1.0
        series = self._by_ccy.get(currency)
        if not series:
            return None
        chosen = None
        for d, rate in series:
            if d <= as_of_date:
                chosen = rate
            else:
                break
        return chosen


def generate_fx(reg: Registry, anchor: str) -> tuple[dict, FxSeries]:
    """Build the FX artifact (daily window + quarter-end anchors) and the lookup series."""
    anchor_d = date.fromisoformat(anchor)
    quote_currencies = [c["code"] for c in reg.currencies if not c.get("is_base")]
    dates = sorted(set(reg.calendar["daily_dates"]) | set(_QUARTER_END.values()))

    rates: list[dict] = []
    for d in dates:
        on = date.fromisoformat(d)
        for ccy in quote_currencies:
            rates.append({
                "quote_currency": ccy,
                "base_currency": "USD",
                "rate": _rate(ccy, anchor_d, on),
                "as_of_date": d,
            })

    artifact = {
        "source_system": "marina",
        "anchor_as_of_date": anchor,
        "base_currency": "USD",
        "quote_currencies": quote_currencies,
        "rates": rates,
    }
    return artifact, FxSeries(rates)
