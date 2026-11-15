"""Utilization bands — the one definition of WARNING (> 85%) and BREACH (> 100%) (T1.3, R-04).

Always evaluated on the USD figure (agents/CLAUDE.md). Classifications are computed here, from
values, never parsed from prose (root rule 11, P46).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Final, Literal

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


def bands_sentence() -> str:
    """The bands as prompt prose — byte-identical to the clause in the default narration prompt.

    Rendered into ``persona.NARRATION_SYSTEM`` since T4.4; the prompt snapshots
    (tests/integration/test_prompt_snapshots.py) prove the swap changed nothing.
    """
    w, b = int(WARNING_UTILIZATION_PCT), int(BREACH_UTILIZATION_PCT)
    return (f"OK = utilization_pct <= {w}; WARNING = utilization_pct > {w} and "
            f"<= {b}; BREACH = utilization_pct > {b}.")
