"""Mechanical graders for the evaluation suite (P52).

The suite answers four questions the deterministic tests structurally cannot:
did the orchestrator route to the right specialists, did they call the right tools, did the data
come from the right source systems, and does the prose contain any number nobody grounded.

Nothing here asks a model to judge a model. Severity and classification stay code-computed
(agents rule 8), and so does grading.

``NumericWhitelist`` implements the check ``tests/CLAUDE.md`` has specified since Phase 2 and that
had never been built: every numeric token in a final response must match, after normalising
formatting, units and rounding, a value in the recorded tool outputs or in the scenario's manifest
entry. It is explicitly a **heuristic**. What it does NOT police, stated honestly:

- **Signs.** Magnitudes are compared, so a sign flip on a signed P&L would pass. Sign is
  code-derived from the payload, not narrated, so this is not the layer that would catch it.
- **Digits inside data-supplied labels.** "2008 Crisis Replay", "Rate Shock +300bps" and a ticket
  summary reading "~15 min behind real time" are grounded by the string they came from. A model
  quoting its own source is not hallucinating; the cost is that a fabricated figure which happens
  to appear as a substring of some label would be missed.
- **Non-numeric prose.** Policed by the per-claim provenance checks, not by content matching.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

# Regions that are never data claims. Masked BEFORE extraction, so a digit inside a ticket key or
# an ISO date can never be mistaken for a figure. Order matters: the longer identifier forms must
# be masked before the bare-year rule eats part of them.
_MASKS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\d{4}-\d{2}-\d{2}"),                       # ISO date 2026-07-01
    re.compile(r"\b\d{4}-Q\d\b"),                           # reporting period 2026-Q2
    re.compile(r"\b[A-Z][A-Z0-9]*(?:[_-][A-Z0-9]+)+\b"),    # GS_001_NYC, CHEN-741, SCN-RATE-300BP
    re.compile(r"\b20[2-3]\d\b"),                           # a bare year
)

# $2.37B / €1,234.56 / 86.99% / 2,373,000,000 / 0.48
_TOKEN = re.compile(
    r"(?P<cur>[$€£¥])?\s?"
    r"(?P<num>\d[\d,]*(?:\.\d+)?)"
    r"\s?(?P<suffix>%|[BMK]\b|billion\b|million\b|thousand\b)?",
    re.IGNORECASE,
)

_SCALES: dict[str, float] = {
    "b": 1e9, "billion": 1e9,
    "m": 1e6, "million": 1e6,
    "k": 1e3, "thousand": 1e3,
}

# Policy constants, not data: the WARNING/BREACH thresholds are stated in prose all the time
# ("above the 85% warning threshold"). They come from the platform, not from a tool result.
_POLICY_CONSTANTS = {85.0, 100.0}

# Bare integers this small are counts and ordinals ("three month-ends", "2 specialists"), never
# figures. Anything carrying a currency symbol, a scale suffix or a percent sign is exempt from
# this rule and is always graded.
_SMALL_INT_CEILING = 12


class NumericToken:
    """One extracted numeric token.

    ``scale`` is the multiplier its unit suffix implies (1e9 for ``B``/``billion``), or None when
    the token carries no scale. It is the only licence to divide a grounded value before
    comparing — a bare ``87`` must never be allowed to match 8.7e10.
    """

    __slots__ = ("text", "value", "decimals", "scale")

    def __init__(self, text: str, value: float, decimals: int, scale: float | None) -> None:
        self.text = text
        self.value = value
        self.decimals = decimals
        self.scale = scale

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"NumericToken({self.text!r})"


def extract_tokens(text: str) -> list[NumericToken]:
    """Every numeric token in ``text`` that could be a data claim."""
    masked = text
    for pattern in _MASKS:
        masked = pattern.sub(lambda m: "\x00" * len(m.group(0)), masked)

    tokens: list[NumericToken] = []
    for match in _TOKEN.finditer(masked):
        raw_num = match.group("num")
        if "\x00" in match.group(0):
            continue
        suffix = (match.group("suffix") or "").lower()
        has_unit = bool(match.group("cur")) or bool(suffix)
        try:
            num = float(raw_num.replace(",", ""))
        except ValueError:  # pragma: no cover - the regex cannot produce this
            continue

        if not has_unit and num.is_integer() and num <= _SMALL_INT_CEILING:
            continue
        if suffix == "%" and num in _POLICY_CONSTANTS:
            continue
        if not has_unit and num in _POLICY_CONSTANTS:
            continue

        decimals = len(raw_num.split(".")[1]) if "." in raw_num else 0
        scale = _SCALES[suffix] if suffix and suffix != "%" else None
        tokens.append(NumericToken(match.group(0).strip(), num, decimals, scale))
    return tokens


# ---------------------------------------------------------------------------
# The whitelist
# ---------------------------------------------------------------------------


def _walk(obj: Any, numbers: set[float], texts: list[str]) -> None:
    """Collect every grounded number and every grounded string, at any nesting depth.

    Both are evidence. Numbers are the obvious kind. Strings matter because plenty of legitimate
    figures in a claim are quoted straight out of a *label* the data supplied — the scenario name
    "2008 Crisis Replay", the shock "Rate Shock +300bps", a ticket summary "~15 min behind real
    time". Those digits were never computed by anything; refusing to ground them would flag the
    agent for faithfully repeating its own source.

    A list's length is grounded too: "44 linked issues" is a count over a complete grounded list,
    which is exactly the LLM-side analysis P11 asks for.
    """
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        numbers.add(float(obj))
    elif isinstance(obj, dict):
        for value in obj.values():
            _walk(value, numbers, texts)
    elif isinstance(obj, (list, tuple)):
        numbers.add(float(len(obj)))
        for value in obj:
            _walk(value, numbers, texts)
    elif isinstance(obj, str):
        texts.append(obj)
        # Numeric strings do occur in envelopes; a date string must not become a figure.
        if re.fullmatch(r"-?\d+(?:\.\d+)?", obj):
            numbers.add(float(obj))


class NumericWhitelist:
    """Grounded values a narrative is allowed to state.

    Feed it whatever evidence the tier has: recorded tool outputs (deterministic tier) or the
    scenario manifest entry plus direct gateway reads (live tier, which cannot reach the
    in-process guard).
    """

    def __init__(self) -> None:
        self._values: set[float] = set()
        self._texts: list[str] = []

    def add(self, obj: Any) -> "NumericWhitelist":
        _walk(obj, self._values, self._texts)
        return self

    def add_all(self, objs: Iterable[Any]) -> "NumericWhitelist":
        for obj in objs:
            self.add(obj)
        return self

    @property
    def size(self) -> int:
        return len(self._values)

    def matches(self, token: NumericToken) -> bool:
        """True when the token equals a grounded value at the token's own precision.

        The comparison happens in the token's display space, which is how the figure was written
        in the first place: ``$2.37B`` grounds against ``2373000000.0`` because
        ``round(2373000000.0 / 1e9, 2) == 2.37`` — the same arithmetic
        ``shared/formatting.py::format_usd_billions`` performs.

        Magnitudes are compared, not signs. Signed P&L reaches the reader as ``$-1.14B``, where
        the minus sits outside the currency symbol and belongs to the prose, not the token. A
        fabricated magnitude is still caught; only a sign flip would slip through, and sign is
        already code-derived from the payload rather than narrated.
        """
        target = round(abs(token.value), token.decimals)
        for grounded in self._values:
            magnitude = abs(grounded)
            if round(magnitude, token.decimals) == target:
                return True
            # Dividing is licensed ONLY by an explicit scale suffix, so a bare integer can never
            # be grounded by an unrelated value three orders of magnitude away.
            if token.scale is not None and round(magnitude / token.scale, token.decimals) == target:
                return True
        return self._in_grounded_text(token)

    def _in_grounded_text(self, token: NumericToken) -> bool:
        """The digits appear verbatim inside a string the data supplied (a name, a label, a summary)."""
        digits = token.text.lstrip("$€£¥ ").rstrip("%").strip()
        if not digits:
            return False
        return any(digits in text for text in self._texts)

    def unmatched(self, text: str) -> list[str]:
        """Every numeric token in ``text`` that no grounded value explains."""
        return [t.text for t in extract_tokens(text) if not self.matches(t)]


# ---------------------------------------------------------------------------
# Routing / tool / provenance assertions
# ---------------------------------------------------------------------------


def assert_routing(actual: Iterable[str], expected: Iterable[str]) -> None:
    """The orchestrator ran exactly the expected specialists."""
    actual_set, expected_set = set(actual), set(expected)
    assert actual_set == expected_set, (
        f"wrong specialists: ran {sorted(actual_set)}, expected {sorted(expected_set)} "
        f"(missing {sorted(expected_set - actual_set)}, "
        f"unexpected {sorted(actual_set - expected_set)})"
    )


def assert_tools_used(actual: Iterable[str], expected: Iterable[str]) -> None:
    """Every expected tool actually grounded a result. Extra tools are allowed."""
    actual_set, expected_set = set(actual), set(expected)
    missing = expected_set - actual_set
    assert not missing, f"expected tools never grounded a result: {sorted(missing)} (got {sorted(actual_set)})"


def assert_tools_in_scope(calls: Iterable[tuple[str, str]]) -> None:
    """No agent called a tool outside its registry scope.

    Checked against the real ``AGENT_SCOPES``/``agent_can_call`` from the gateway registry, so a
    scope change that widens an agent's reach fails here without anyone updating a fixture.
    """
    from gateway_app.registry import (  # imported lazily: needs the gateway path
        TOOLS,
        agent_can_call,
    )

    violations = [
        (agent, tool)
        for agent, tool in calls
        if tool in TOOLS and not agent_can_call(agent, TOOLS[tool])
    ]
    assert not violations, f"agents called tools outside their scope: {violations}"


def assert_source_systems(actual: Iterable[str], expected: Iterable[str]) -> None:
    """The answer is traceable to exactly the expected source systems (S7–S9)."""
    actual_set, expected_set = set(actual), set(expected)
    missing = expected_set - actual_set
    assert not missing, (
        f"answer not traceable to {sorted(missing)}; source_systems were {sorted(actual_set)}"
    )
