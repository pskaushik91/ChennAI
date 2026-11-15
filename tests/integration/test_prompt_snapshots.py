"""Byte-for-byte snapshots of every prompt and code-rendered text (refactor plan T0.5).

The refactor's Phases 1-6 move code without changing behaviour, and many of those moves re-derive
strings from a new source — labels, roster order, thresholds. A one-character drift in a prompt is
invisible to every behavioural suite and only shows up as a changed model answer, so each string is
pinned here, captured from the tree at ``f944fd9``.

Rules:
* Phases 1-6 never regenerate these files. A failure there means the move changed a string — fix
  the move, not the snapshot.
* Phase 8 regenerates them deliberately, one task at a time:
  ``CHENNAI_UPDATE_SNAPSHOTS=1 pytest tests/integration/test_prompt_snapshots.py``.
* Every accessor lives in ``SNAPSHOTS`` below. When a later task moves a prompt, it edits the one
  line that reaches it — never a ``.txt`` file.

Where it matters, the snapshot is the string actually SENT to the model, captured by a recording
LLM double, not the module constant: the specialist system prompt gains its ``REPORTING DATES``
suffix only inside ``run_agent``. No stack, no seeds, no network, no clock.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Awaitable, Callable

import anyio
import pytest
from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality

from agents._runtime import RunContext, TurnRequest, run_agent
from agents._runtime.results import material_findings_directive
from agents._runtime.tools import calculator_tool
from agents.domain.persona import CALCULATOR_FIELD_HINT
from agents.evaluator import evaluator as evaluator_mod
from agents.evaluator import roster as evaluator_roster
from agents.load import load_agent_module
from agents.orchestrator import orchestrator as orch

SNAPSHOT_DIR = Path(__file__).resolve().parent / "snapshots"
_UPDATE = os.environ.get("CHENNAI_UPDATE_SNAPSHOTS") == "1"

SPECIALISTS = ("nse-stress", "limmon", "jira", "capital-rwa", "gsst-hvar", "release-notes")


# ---- doubles ---------------------------------------------------------------------------------
class _RecordingLLM:
    """Records every chat-completions call and answers with plain text (no tool calls)."""

    def __init__(self, reply: str = "ok") -> None:
        self.calls: list[dict[str, Any]] = []
        self._reply = reply
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        msg = SimpleNamespace(content=self._reply, tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


class _FakeGateway:
    """Returns a fixed tool list, so rendering is pinned without the registry or a transport."""

    def __init__(self, tools: list[dict] | None = None) -> None:
        self._tools = tools or []

    async def list_tools(self, agent: str) -> list[dict]:
        return list(self._tools)


# A fixed, fake tool list: three source systems, deliberately out of alphabetical order, with
# one system that has no display label, so label lookup and ordering are both pinned.
_FAKE_TOOLS = [
    {"name": "limits.get_status", "source_system": "lms",
     "description": "Limit status for one counterparty. Use for a named entity."},
    {"name": "credit_risk.get_nse", "source_system": "madrisk-credit",
     "description": "NSE for one counterparty. Returns the record."},
    {"name": "credit_risk.list_nse", "source_system": "madrisk-credit",
     "description": "All counterparties' NSE"},
    {"name": "mystery.get_thing", "source_system": "unlabelled-system",
     "description": "An unlabelled system. Second sentence."},
]


def _claim(text: str, source: str, tool: str, value: float | None = None,
           unit: str | None = None) -> Claim:
    return Claim(text=text, value=value, unit=unit, source_system=source, tool=tool,
                 as_of_date="2026-07-01", data_quality=DataQuality.COMPLETE)


def _two_agent_results() -> tuple[list[AgentResult], list[str]]:
    """A fixed cross-domain result: two agents, three source systems, one warning."""
    nse = AgentResult(
        agent="nse-stress", status=AgentStatus.OK, correlation_id="snap-1",
        claims=[
            _claim("NSE for Golden State Securities (demo) is $1.23B.", "madrisk-credit",
                   "credit_risk.get_nse", 1.23e9, "USD"),
            _claim("Stressed NSE under Rate Shock +300bps is $1.50B.", "stress-analyzer",
                   "stress.get_scenario", 1.5e9, "USD"),
        ],
        narrative="NSE is $1.23B, rising to $1.50B under stress.",
    )
    limmon = AgentResult(
        agent="limmon", status=AgentStatus.OK, correlation_id="snap-1",
        claims=[_claim("Utilization is 92.0% of the $1.34B hard limit.", "lms",
                       "limits.get_status", 92.0, "%")],
        warnings=["HARD BREACH at PRODUCT level: Derivatives 104.0%"],
        narrative="  Utilization sits at 92.0% (WARNING).  ",
    )
    return [nse, limmon], ["nse-stress", "limmon"]


# ---- accessors: the ONE place a later move edits -----------------------------------------------
def _ctx(llm: _RecordingLLM) -> RunContext:
    return RunContext(correlation_id="snap-1", llm=llm, default_model="snapshot-model",
                      gateway=_FakeGateway(), resolver=None)


async def _sent_specialist_system(name: str) -> str:
    spec = load_agent_module(name).build_spec()
    llm = _RecordingLLM()
    await run_agent(spec, TurnRequest("hello"), _ctx(llm))
    return llm.calls[0]["messages"][0]["content"]


async def _sent_resolve_tool() -> str:
    spec = load_agent_module("jira").build_spec()
    llm = _RecordingLLM()
    await run_agent(spec, TurnRequest("hello"), _ctx(llm))
    resolve = [t for t in llm.calls[0]["tools"] if t["function"]["name"] == "resolve_counterparty"]
    return json.dumps(resolve[0], indent=2, sort_keys=True)


async def _calculator_tool() -> str:
    return json.dumps(calculator_tool(CALCULATOR_FIELD_HINT).descriptor, indent=2, sort_keys=True)


async def _conversation_system() -> str:
    orch._MANIFEST_CACHE.clear()
    try:
        manifest = await orch._capability_manifest(_FakeGateway(_FAKE_TOOLS))
    finally:
        orch._MANIFEST_CACHE.clear()
    return orch._CONVERSATION_SYSTEM.format(manifest=manifest)


async def _synthesis_fact_block() -> str:
    results, _ = _two_agent_results()
    llm = _RecordingLLM()
    await orch._synthesize(llm, "snapshot-model", "How exposed are we to Goldman?", results)
    return llm.calls[0]["messages"][1]["content"]


async def _sectioned_narrative() -> str:
    results, agents = _two_agent_results()
    return orch._sectioned_narrative(results, agents) or ""


async def _evaluator_roster() -> str:
    return evaluator_roster.render(evaluator_roster.build_roster())


async def _const(value: str) -> str:
    return value


def _spec_attr(name: str, attr: str) -> Callable[[], Awaitable[str]]:
    return lambda: _const(getattr(load_agent_module(name).build_spec(), attr))


SNAPSHOTS: dict[str, Callable[[], Awaitable[str]]] = {
    **{f"specialist_{n}_system_sent": (lambda n=n: _sent_specialist_system(n)) for n in SPECIALISTS},
    **{f"specialist_{n}_narration_system": _spec_attr(n, "narration_system") for n in SPECIALISTS},
    **{f"specialist_{n}_capability_message": _spec_attr(n, "capability_message")
       for n in SPECIALISTS},
    "tool_calculate": _calculator_tool,
    "tool_resolve_counterparty": _sent_resolve_tool,
    "orchestrator_router_system": lambda: _const(orch._ROUTER_SYSTEM),
    "orchestrator_conversation_system": _conversation_system,
    "orchestrator_synthesis_system": lambda: _const(orch._SYNTHESIS_SYSTEM),
    "orchestrator_enrich_single_system": lambda: _const(orch._ENRICH_SINGLE_SYSTEM),
    "orchestrator_synthesis_fact_block": _synthesis_fact_block,
    "orchestrator_sectioned_narrative": _sectioned_narrative,
    "evaluator_system": lambda: _const(evaluator_mod._SYSTEM),
    "evaluator_roster": _evaluator_roster,
    "material_findings_directive": lambda: _const(material_findings_directive(
        ["HARD BREACH at PRODUCT level: Derivatives 104.0%", "SOFT limit expires in 7 days"])),
}


@pytest.mark.parametrize("name", sorted(SNAPSHOTS))
def test_prompts_unchanged(name: str) -> None:
    actual = anyio.run(SNAPSHOTS[name])
    path = SNAPSHOT_DIR / f"{name}.txt"
    if _UPDATE:
        SNAPSHOT_DIR.mkdir(exist_ok=True)
        path.write_text(actual, encoding="utf-8")
    assert path.exists(), f"missing snapshot {path.name}; see this module's docstring"
    expected = path.read_text(encoding="utf-8")
    assert actual == expected, (
        f"{name} drifted from its snapshot. Phases 1-6 must not change prompt text; "
        "fix the move, or (Phase 8 only) regenerate deliberately."
    )


def test_every_snapshot_file_has_an_accessor() -> None:
    """A snapshot nobody checks is a false comfort: orphans fail."""
    on_disk = {p.stem for p in SNAPSHOT_DIR.glob("*.txt")}
    assert on_disk == set(SNAPSHOTS)
