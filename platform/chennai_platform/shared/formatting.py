"""Display formatting helpers. USD is stored numerically; formatted only for display."""

from __future__ import annotations


def format_usd_billions(value_usd: float) -> str:
    """Format a numeric USD amount as ``$X.XXB`` (2 decimals), per agent display rules."""
    return f"${value_usd / 1_000_000_000:.2f}B"


def format_pct(value_pct: float) -> str:
    """Format a percentage value (already 0-100 scale) as ``NN.N%`` (1 decimal)."""
    return f"{value_pct:.1f}%"


# ISO-style symbols for ChennAI's currency set (display only; USD stays reporting currency).
_CCY_SYMBOL = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "SGD": "S$"}


def format_native_billions(value_native: float, currency: str) -> str:
    """Format a native-currency amount as ``<sym>X.XXB`` (2 decimals). JPY has no minor units."""
    sym = _CCY_SYMBOL.get(currency, currency + " ")
    return f"{sym}{value_native / 1_000_000_000:.2f}B"


def format_fx_money(
    value_usd: float,
    currency: str,
    value_native: float | None,
    fx_rate_used: float | None,
    fx_as_of: str | None,
) -> str:
    """Grounded money display: USD for USD-booked; native + USD + rate + FX as-of otherwise.

    Never does arithmetic — every figure is passed in already grounded (P11). Example:
    ``€1.21B (≈ $1.31B @ 1.0842, FX as-of 2026-07-01)``.
    """
    if currency == "USD" or value_native is None or fx_rate_used is None:
        return format_usd_billions(value_usd)
    native = format_native_billions(value_native, currency)
    usd = format_usd_billions(value_usd)
    asof = f", FX as-of {fx_as_of}" if fx_as_of else ""
    return f"{native} (≈ {usd} @ {fx_rate_used:g}{asof})"
