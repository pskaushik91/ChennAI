"""Utilization bands — the one definition of WARNING (> 85%) and BREACH (> 100%) (T1.3, R-04).

Always evaluated on the USD figure (agents/CLAUDE.md). Classifications are computed here, from
values, never parsed from prose (root rule 11, P46) — and handed to the model on each row
(``annotate_utilization``) rather than restated in a prompt.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any, Final, Literal

from chennai_platform.contracts import Claim

WARNING_UTILIZATION_PCT: Final = 85.0
BREACH_UTILIZATION_PCT: Final = 100.0

UtilizationFlag = Literal["OK", "WARNING", "BREACH"]
_RANK: Final = {"OK": 0, "WARNING": 1, "BREACH": 2}


def utilization_flag(pct: float) -> UtilizationFlag:
    """``> 100`` → BREACH, ``> 85`` → WARNING, otherwise OK. Both bounds are exclusive."""
    if pct > BREACH_UTILIZATION_PCT:
        return "BREACH"
    if pct > WARNING_UTILIZATION_PCT:
        return "WARNING"
    return "OK"


def severity_for(pcts: Iterable[float]) -> UtilizationFlag | None:
    """The worst flag over ``pcts``; ``None`` when there are none."""
    flags = [utilization_flag(p) for p in pcts]
    return max(flags, key=_RANK.__getitem__) if flags else None


def severity_of_claims(claims: Sequence[Claim]) -> UtilizationFlag | None:
    """The answer's risk flag: the worst band over the grounded ``%`` claims (T7.2, P73).

    Computed from claim VALUES, never from free-text warnings, so a line that merely mentions the
    word 'BREACH' cannot raise a false signal. On a trend turn the claims span several reporting
    dates (P41); severity describes the CURRENT state, so only the most recent date's figures
    count — a limit that breached in April must not keep flying a red badge after remediation.
    """
    pct = [c for c in claims if c.unit == "%" and c.value is not None]
    if not pct:
        return None
    latest = max(c.as_of_date for c in pct)
    return severity_for(c.value for c in pct if c.as_of_date == latest)


def annotate_utilization(data: Any) -> Any:
    """``data`` with a code-computed ``utilization_flag`` beside every ``utilization_pct`` (T8.2, P76).

    The narration and calculator rows then carry the classification itself, so no prompt has to
    restate the bands (root rule 11, P46). Returns a new structure; the input is never mutated, and
    a row that already carries a ``utilization_flag`` keeps it.
    """
    if isinstance(data, list):
        return [annotate_utilization(v) for v in data]
    if not isinstance(data, dict):
        return data
    out = {k: annotate_utilization(v) for k, v in data.items()}
    pct = data.get("utilization_pct")
    if isinstance(pct, (int, float)) and not isinstance(pct, bool) and "utilization_flag" not in data:
        out["utilization_flag"] = utilization_flag(float(pct))
    return out
