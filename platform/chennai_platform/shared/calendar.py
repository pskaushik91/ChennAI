"""Canonical reporting calendar constants (decision P41).

The anchor date and the month-end reporting snapshots live here — in platform — rather than in
``data/canonical`` because three unrelated layers need them and none may import another's
internals (root rule 1):

* ``data/canonical/build.py`` bakes them into ``registry.json`` (seed generation);
* the agents quote them in their prompts so the model knows which dates it may ask for;
* the orchestrator uses the anchor as its as-of fallback when a claim carries no date.

**Snapshot dates are what agents compare.** The first three are month-end reporting dates; the
last is the anchor ("current"). Every domain that is date-stamped carries data on all four, so a
comparison across any pair reconciles across systems.
"""

from __future__ import annotations

ANCHOR_AS_OF_DATE = "2026-07-01"

#: Month-end reporting snapshots, oldest first, followed by the anchor. Every entry is also a
#: member of the daily calendar, so a daily-series lookup on any of them is exact.
SNAPSHOT_DATES: tuple[str, ...] = (
    "2026-04-30",
    "2026-05-31",
    "2026-06-30",
    ANCHOR_AS_OF_DATE,
)

#: The three month-ends alone — the trend series, excluding "current".
MONTH_END_SNAPSHOTS: tuple[str, ...] = SNAPSHOT_DATES[:-1]


def snapshot_dates_sentence() -> str:
    """One line naming the available snapshots, for embedding in agent prompts."""
    months = ", ".join(MONTH_END_SNAPSHOTS)
    return (
        f"Reporting snapshots available on every date-stamped tool: {months} (month-end) "
        f"and {ANCHOR_AS_OF_DATE} (current). Daily history runs back ~90 days from "
        f"{ANCHOR_AS_OF_DATE}. For a trend or comparison question, call the tool once per date."
    )
