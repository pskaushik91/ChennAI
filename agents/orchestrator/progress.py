"""Progress events for the API's SSE endpoint (P28/P45; refactor plan T5.5).

Kept apart from ``orchestrator.py`` only so ``fanout.py`` can emit stages without importing the
pipeline that imports it; ``orchestrator.py`` re-exports all three names. ``Stage`` values are the
exact strings on the wire — ``ChatProgressEvent.stage`` stays ``str`` until T7.4.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum


class Stage(StrEnum):
    CLASSIFYING = "classifying"
    RESOLVING_ENTITIES = "resolving_entities"
    AGENT_STARTED = "agent_started"
    AGENT_FINISHED = "agent_finished"
    SYNTHESIZING = "synthesizing"
    EVALUATING = "evaluating"
    FINAL = "final"            # emitted by the API once the answer is ready, never by the pipeline


# progress(stage, agent, status). ``status`` is set only on ``agent_finished``.
ProgressCallback = Callable[[str, str | None, str | None], None]


class ProgressEmitter:
    """Calls the callback, if any, and never lets it raise: progress is telemetry, not the answer."""

    def __init__(self, callback: ProgressCallback | None) -> None:
        self._callback = callback

    def __call__(self, stage: Stage, agent: str | None = None, status: str | None = None) -> None:
        if self._callback is None:
            return
        try:
            self._callback(stage.value, agent, status)
        except Exception:  # progress is telemetry; never break the answer
            pass
