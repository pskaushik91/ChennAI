"""Progress events for the API's SSE endpoint (P28/P45; refactor plan T5.5).

Kept apart from ``orchestrator.py`` only so ``fanout.py`` can emit stages without importing the
pipeline that imports it; ``orchestrator.py`` re-exports all three names. ``Stage`` itself lives in
the chat contract (T7.4, P75), so the orchestrator, the API and the UI share one vocabulary.
"""

from __future__ import annotations

from collections.abc import Callable

from chennai_platform.contracts.chat import Stage

# progress(stage, agent, status). ``status`` is set only on ``agent_finished``.
ProgressCallback = Callable[[Stage, str | None, str | None], None]


class ProgressEmitter:
    """Calls the callback, if any, and never lets it raise: progress is telemetry, not the answer."""

    def __init__(self, callback: ProgressCallback | None) -> None:
        self._callback = callback

    def __call__(self, stage: Stage, agent: str | None = None, status: str | None = None) -> None:
        if self._callback is None:
            return
        try:
            self._callback(stage, agent, status)
        except Exception:  # progress is telemetry; never break the answer
            pass
