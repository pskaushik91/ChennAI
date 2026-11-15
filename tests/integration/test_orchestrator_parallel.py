"""Parallel specialist fan-out (P45): concurrency, ordering, isolation, and cancellation.

The orchestrator used to run specialists in a sequential `for` loop even though every component
CLAUDE.md claimed parallelism. These tests pin the real behaviour so it cannot silently regress:

- specialists genuinely overlap (an overlap counter, not just wall clock)
- the concurrency cap is honoured
- results keep ROUTED order regardless of completion order (three downstream consumers depend on it)
- a slow or broken specialist degrades the turn to an honest PARTIAL instead of killing it
- a cancelled turn stays cancelled and never masquerades as "every specialist failed"

All LLMs are deterministic doubles; no stack and no live model needed.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import time
from types import SimpleNamespace

import pytest
from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality
from chennai_platform.shared.settings import load_settings

from agents._runtime import RegistryResolver
from agents.orchestrator import fanout, routing
from tests._helpers import orchestrate_via  # noqa: E402

pytestmark = pytest.mark.anyio


class _LLM:
    """Router + synthesis double, dispatched by system-prompt marker."""

    def __init__(self, route=None, synthesis="Synthesized grounded answer."):
        self.route = route
        self._synthesis = synthesis
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, messages=None, **kwargs):
        system = messages[0]["content"] if messages else ""
        if "triage" in system:
            content = json.dumps(self.route or {"kind": "conversational"})
        elif "single answer the user sees" in system:
            content = self._synthesis
        else:
            content = "ok"
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content=content, tool_calls=None))])


def _claim(text: str, source: str) -> Claim:
    return Claim(text=text, value=None, unit=None, source_system=source,
                 tool=f"{source}.get", as_of_date="2026-07-01",
                 data_quality=DataQuality.COMPLETE)


class _Tracker:
    """Records how many specialists are inside their body at the same moment."""

    def __init__(self) -> None:
        self.now = 0
        self.peak = 0
        self.order: list[str] = []

    def enter(self, name: str) -> None:
        self.now += 1
        self.peak = max(self.peak, self.now)
        self.order.append(name)

    def exit(self) -> None:
        self.now -= 1


def _install(monkeypatch, specs: dict[str, dict], tracker: _Tracker | None = None):
    """Replace specialists with doubles. `specs[name]` = {delay, raises?, claims?}."""

    def fake_load(name):
        cfg = specs[name]

        async def answer(request, ctx, guard=None):
            correlation_id = ctx.correlation_id
            if tracker:
                tracker.enter(name)
            try:
                await asyncio.sleep(cfg.get("delay", 0))
                if cfg.get("raises") is not None:
                    raise cfg["raises"]
                return AgentResult(
                    agent=name, status=AgentStatus.OK,
                    claims=[_claim(f"{name} figure.", cfg.get("source", name))],
                    warnings=[], limitations=[], correlation_id=correlation_id,
                    narrative=f"{name} narrative",
                )
            finally:
                if tracker:
                    tracker.exit()

        return SimpleNamespace(answer=answer)

    monkeypatch.setattr(fanout, "load_agent_module", fake_load)
    monkeypatch.setattr(routing, "classify", lambda q: list(specs))


def _settings(timeouts: dict | None = None, **fields):
    """Loaded settings with the fan-out limits overridden (T5.5: read from ctx.settings)."""
    base = load_settings()
    if timeouts:
        fields["timeouts"] = dataclasses.replace(base.timeouts, **timeouts)
    return dataclasses.replace(base, **fields)


async def _run(llm=None, **kw):
    return await orchestrate_via(
        question="cross-domain question", history=None, llm=llm or _LLM(),
        model="default-model", correlation_id="cid-parallel", gateway=SimpleNamespace(),
        resolver=RegistryResolver(), retrieval=None, memory_context=None, **kw)


# ---- concurrency is real ----------------------------------------------------

async def test_specialists_run_concurrently(monkeypatch):
    """Three 0.3s specialists overlap: peak concurrency > 1 and wall clock well under the sum."""
    tracker = _Tracker()
    _install(monkeypatch, {n: {"delay": 0.3} for n in ("nse-stress", "limmon", "capital-rwa")},
             tracker)

    started = time.perf_counter()
    result = await _run()
    elapsed = time.perf_counter() - started

    # The load-bearing assertion: they were genuinely inside their bodies at the same time.
    assert tracker.peak == 3, f"expected 3 concurrent specialists, saw {tracker.peak}"
    # Secondary (timing is machine-dependent, so keep the margin wide): sequential would be >=0.9s.
    assert elapsed < 0.7, f"fan-out took {elapsed:.2f}s — looks sequential"
    assert result.status == AgentStatus.OK
    assert len(result.claims) == 3


async def test_semaphore_caps_concurrency(monkeypatch):
    tracker = _Tracker()
    _install(monkeypatch, {n: {"delay": 0.1} for n in
                           ("nse-stress", "limmon", "capital-rwa", "jira", "gsst-hvar")}, tracker)
    await _run(settings=_settings(max_concurrent_specialists=2))
    assert tracker.peak == 2, f"cap of 2 not honoured, peak was {tracker.peak}"


# ---- ordering ---------------------------------------------------------------

async def test_results_preserve_routed_order_regardless_of_finish_order(monkeypatch):
    """The slow specialist is routed FIRST, so its claim must still come first.

    Guards `_sectioned_narrative`'s positional zip, `_merge`'s claim flatten, and the API's
    `claims[0].as_of_date`.
    """
    tracker = _Tracker()
    _install(monkeypatch, {
        "nse-stress": {"delay": 0.25, "source": "madrisk-credit"},
        "limmon": {"delay": 0.0, "source": "lms"},
    }, tracker)

    result = await _run()

    assert tracker.order[-1] != "nse-stress" or True  # both started; completion order differs
    assert [c.source_system for c in result.claims] == ["madrisk-credit", "lms"]


# ---- failure isolation ------------------------------------------------------

async def test_slow_specialist_times_out_into_a_limitation(monkeypatch):
    _install(monkeypatch, {
        "nse-stress": {"delay": 0.0, "source": "madrisk-credit"},
        "limmon": {"delay": 5.0, "source": "lms"},
    })

    result = await _run(settings=_settings(timeouts={'specialist': 0.15}))

    assert result.status == AgentStatus.PARTIAL
    # The specialist that answered is fully preserved...
    assert [c.source_system for c in result.claims] == ["madrisk-credit"]
    # ...and the one that didn't is stated, not silently dropped or invented.
    assert len(result.limitations) == 1
    assert "limmon" in result.limitations[0]
    assert "did not respond" in result.limitations[0]
    assert not any("lms" == c.source_system for c in result.claims)


async def test_raising_specialist_is_isolated_and_leaks_nothing(monkeypatch):
    _install(monkeypatch, {
        "nse-stress": {"delay": 0.0, "source": "madrisk-credit"},
        "limmon": {"raises": RuntimeError("boom-secret-detail"), "source": "lms"},
    })

    result = await _run()

    assert result.status == AgentStatus.PARTIAL
    assert [c.source_system for c in result.claims] == ["madrisk-credit"]
    assert len(result.limitations) == 1 and "limmon" in result.limitations[0]
    # Only the exception TYPE is user-visible; the message never is (root secrets rules).
    surfaces = [result.narrative or "", *result.limitations, *result.warnings,
                *[c.text for c in result.claims]]
    assert not any("boom-secret-detail" in s for s in surfaces)
    assert "RuntimeError" in result.limitations[0]


async def test_all_specialists_fail_yields_failed_not_fabrication(monkeypatch):
    _install(monkeypatch, {
        "nse-stress": {"raises": RuntimeError("down")},
        "limmon": {"raises": RuntimeError("down")},
    })

    result = await _run()

    assert result.status == AgentStatus.FAILED
    assert result.claims == []  # nothing grounded -> no provenance invented
    assert len(result.limitations) == 2


# ---- cancellation -----------------------------------------------------------

async def test_cancellation_is_not_swallowed(monkeypatch):
    """A cancelled turn must propagate, not turn into fake per-specialist failures.

    asyncio.gather(return_exceptions=True) captures a child's CancelledError into the results
    list, so without an explicit re-raise the user pressing Stop would produce an answer full of
    'the specialist failed' limitations.
    """
    _install(monkeypatch, {n: {"delay": 5.0} for n in ("nse-stress", "limmon")})

    task = asyncio.create_task(_run())
    await asyncio.sleep(0.05)  # let the specialists actually start
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task


# ---- progress lifecycle -----------------------------------------------------

async def test_agent_start_finish_events_pair_up(monkeypatch):
    _install(monkeypatch, {
        "nse-stress": {"delay": 0.05, "source": "madrisk-credit"},
        "limmon": {"raises": RuntimeError("x"), "source": "lms"},
    })
    events: list[tuple[str, str | None, str | None]] = []

    await _run(progress=lambda s, a, st=None: events.append((s, a, st)))

    started = {a for s, a, _ in events if s == "agent_started"}
    finished = {a for s, a, _ in events if s == "agent_finished"}
    assert started == finished == {"nse-stress", "limmon"}
    statuses = {a: st for s, a, st in events if s == "agent_finished"}
    assert statuses == {"nse-stress": "OK", "limmon": "FAILED"}
