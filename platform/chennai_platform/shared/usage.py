"""Per-turn LLM cost metering (P86).

``chat_complete`` is the one chat-completions call site (P69), so it reports every call here. A
caller that wants the cost of a unit of work — the API, for one chat turn — opens ``metering()``
around it. The meter lives in a ContextVar, so parallel specialist tasks spawned inside the block
share it without any parameter threading through the agent layer.

Cost is the provider's own figure (``usage.cost``, which OpenRouter returns on every response),
never computed from a price table: a table would be a second, drifting copy of the provider's
prices. A call whose cost the provider did not report — no usage, a non-numeric cost, or a call
cancelled or timed out in flight that may still be billed — is counted as ``unreported`` so a
total can say it is incomplete instead of presenting it as exact.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class ModelTally:
    """Cost of the calls to one model: USD reported, calls made, calls the provider did not price."""

    usd: float = 0.0
    calls: int = 0
    unreported: int = 0


@dataclass
class CostMeter:
    """Accumulates per-model cost for one unit of work. Single event loop: no locking needed."""

    _by_model: dict[str, ModelTally] = field(default_factory=dict)

    def record(self, model: str, cost: Optional[float]) -> None:
        prev = self._by_model.get(model, ModelTally())
        self._by_model[model] = ModelTally(
            usd=prev.usd + (cost or 0.0),
            calls=prev.calls + 1,
            unreported=prev.unreported + (cost is None),
        )

    def tallies(self) -> dict[str, ModelTally]:
        return dict(self._by_model)


_meter: ContextVar[Optional[CostMeter]] = ContextVar("chennai_cost_meter", default=None)


def current_meter() -> Optional[CostMeter]:
    return _meter.get()


@contextmanager
def metering() -> Iterator[CostMeter]:
    """Meter every LLM call made inside the block, including in tasks it spawns."""
    meter = CostMeter()
    token = _meter.set(meter)
    try:
        yield meter
    finally:
        _meter.reset(token)


def reported_cost(response: Any) -> Optional[float]:
    """The provider-reported USD cost of one response, or None when it gave no usable figure."""
    cost = getattr(getattr(response, "usage", None), "cost", None)
    if isinstance(cost, bool) or not isinstance(cost, (int, float)):
        return None
    return float(cost) if math.isfinite(cost) and cost >= 0 else None
