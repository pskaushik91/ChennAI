"""WS3 (P28) + WS5 API surface (P29): SSE progress streaming, LLM-classifier routing with
deterministic fallback, per-agent model application, and agent_models validation.

Orchestrator-level tests fake the specialists (no stack needed); the API SSE test drives
the real nse-stress agent through the gateway and so needs `make dev-up` (skips cleanly).
All LLMs are deterministic doubles — no live calls.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest
from chennai_platform.contracts import AgentResult, AgentStatus, Claim, DataQuality

from agents._runtime import RegistryResolver
from agents.orchestrator import fanout, synthesis
from tests._helpers import make_ctx, make_request, make_runtime, orchestrate_via  # noqa: E402

pytestmark = pytest.mark.anyio


class OrchestratorLLM:
    """A double for the orchestrator's three LLM uses, dispatched by system-prompt marker:
    the router (triage), the conversational reply, and cross-domain synthesis."""

    def __init__(self, route=None, greeting="Hi! I'm ChennAI — ask me about exposure or limits.",
                 synthesis="Synthesized grounded answer."):
        self.route = route or {"kind": "conversational"}
        self._greeting = greeting
        self._synthesis = synthesis
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self.calls = 0

    async def _create(self, messages=None, **kwargs):
        self.calls += 1
        system = messages[0]["content"] if messages else ""
        if "triage" in system:
            content = json.dumps(self.route)
        elif "orchestrating assistant" in system:  # _CONVERSATION_SYSTEM
            content = self._greeting
        elif "single answer the user sees" in system:  # _SYNTHESIS_SYSTEM
            content = self._synthesis
        else:
            content = "ok"
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content=content, tool_calls=None))])


class BoomLLM:
    """Every model call raises — proves safe fallback."""

    def __init__(self):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        raise RuntimeError("model unavailable")


@pytest.fixture()
def fake_agents(monkeypatch):
    """Replace specialists with recorders so routing/model threading is testable stack-free."""
    calls: list[tuple[str, str]] = []

    def fake_load(name):
        async def answer(request, ctx, guard=None):
            model, correlation_id = ctx.model_for(name, request), ctx.correlation_id
            calls.append((name, model))
            return AgentResult(agent=name, status=AgentStatus.OK, claims=[], warnings=[],
                               limitations=[], correlation_id=correlation_id,
                               narrative=f"{name} ok")
        return SimpleNamespace(answer=answer)

    monkeypatch.setattr(fanout, "load_agent_module", fake_load)
    return calls


async def _run(question, llm, *, agent_models=None, progress=None):
    return await orchestrate_via(
        question=question, history=None, llm=llm, model="default-model",
        correlation_id="ws3-test", gateway=SimpleNamespace(), resolver=RegistryResolver(),
        retrieval=None, memory_context=None, agent_models=agent_models, progress=progress,
    )


async def test_deterministic_single_domain_skips_router(fake_agents):
    llm = OrchestratorLLM(route={"kind": "data", "agents": ["jira"]})  # would mis-route if consulted
    await _run("What is Goldman Sachs NSE utilization?", llm)
    assert llm.calls == 0  # clear single-domain turn never reaches the router (fast path)
    assert [a for a, _ in fake_agents] == ["nse-stress"]


async def test_greeting_routes_to_single_conversational_reply(fake_agents):
    """A greeting is answered once by the orchestrator — NEVER fanned out to specialists."""
    llm = OrchestratorLLM(route={"kind": "conversational"}, greeting="Hi there! How can I help?")
    result = await _run("Hi", llm)
    assert fake_agents == []  # no specialist ran
    assert result.agent == "orchestrator" and result.claims == []
    assert result.narrative == "Hi there! How can I help?"


async def test_router_routes_zero_match_data_turn(fake_agents):
    llm = OrchestratorLLM(route={"kind": "data", "agents": ["capital-rwa"]})
    await _run("How healthy is the bank's balance sheet this quarter?", llm)
    assert [a for a, _ in fake_agents] == ["capital-rwa"]


async def test_router_error_on_zero_match_falls_back_to_conversational(fake_agents):
    result = await _run("How healthy is the bank's balance sheet this quarter?", BoomLLM())
    assert fake_agents == []  # honest single-voice nudge, no specialist invented
    assert result.agent == "orchestrator" and result.claims == []
    assert result.narrative  # static fallback greeting/nudge


async def test_router_invalid_agent_names_fall_back_to_conversational(fake_agents):
    llm = OrchestratorLLM(route={"kind": "data", "agents": ["made-up-agent"]})
    result = await _run("How healthy is the bank's balance sheet this quarter?", llm)
    assert fake_agents == [] and result.claims == []


async def test_progress_events_fire_in_order(fake_agents):
    """Bookends stay ordered; the per-specialist pairs interleave arbitrarily (P45).

    Specialists now run concurrently, so asserting an exact event list would assert a scheduling
    accident. What must hold is the lifecycle: fixed stages in order, and every specialist
    starting before it finishes.
    """
    stages: list[tuple[str, str | None, str | None]] = []
    llm = OrchestratorLLM(route={"kind": "data", "agents": ["nse-stress", "limmon"]})
    await _run("Show NSE and limit status for Thames Energy", llm,
               progress=lambda s, a, st=None: stages.append((s, a, st)))

    names = [s for s, _, _ in stages]
    assert names[0] == "classifying"
    assert names[1] == "resolving_entities"
    assert names[-1] == "synthesizing"

    started = [a for s, a, _ in stages if s == "agent_started"]
    finished = [a for s, a, _ in stages if s == "agent_finished"]
    assert set(started) == set(finished) == {"nse-stress", "limmon"}
    assert len(started) == len(finished) == 2  # exactly one pair each, no duplicates
    for agent in started:
        assert names.index("agent_started") <= [i for i, (s, a, _) in enumerate(stages)
                                                if s == "agent_started" and a == agent][0]
        start_i = next(i for i, (s, a, _) in enumerate(stages) if s == "agent_started" and a == agent)
        end_i = next(i for i, (s, a, _) in enumerate(stages) if s == "agent_finished" and a == agent)
        assert start_i < end_i, f"{agent} finished before it started"

    # synthesizing happens only after every specialist has reported in.
    assert max(i for i, (s, _, _) in enumerate(stages) if s == "agent_finished") < len(stages) - 1
    # Every finish carries the specialist's outcome so the UI can badge it.
    assert all(st == "OK" for s, _, st in stages if s == "agent_finished")


async def test_per_agent_models_applied(fake_agents):
    llm = OrchestratorLLM(route={"kind": "data", "agents": ["nse-stress", "limmon"]})
    await _run("Show NSE and limit status for Thames Energy", llm,
         agent_models={"nse-stress": "gpt-5.6-luna"})
    assert dict(fake_agents) == {"nse-stress": "gpt-5.6-luna", "limmon": "default-model"}


async def test_f2_clarification_unchanged(fake_agents):
    result = await _run("What is Meridian's NSE utilization?",
                  OrchestratorLLM(route={"kind": "data", "agents": ["nse-stress"]}))
    assert result.claims == [] and "Meridian".lower() in (result.narrative or "").lower()
    assert fake_agents == []  # no specialist ran


# ---- Cross-domain synthesis (orchestrator composes ONE grounded narrative) ------------------

def _claim(text, source, tool):
    return Claim(text=text, value=None, unit=None, source_system=source, tool=tool,
                 as_of_date="2026-07-01", data_quality=DataQuality.COMPLETE)


def _cross_domain_results():
    return [
        AgentResult(agent="nse-stress", status=AgentStatus.OK,
                    claims=[_claim("Golden State Securities (demo) NSE is $2.37B as of 2026-07-01.",
                                   "madrisk-credit", "credit_risk.get_nse")],
                    warnings=[], limitations=[], correlation_id="c", narrative="nse section"),
        AgentResult(agent="limmon", status=AgentStatus.OK,
                    claims=[_claim("FX Derivatives sub-limit in HARD breach: utilized $0.31B vs limit $0.30B.",
                                   "lms", "limits.get_status")],
                    warnings=[], limitations=[], correlation_id="c", narrative="limmon section"),
    ]


async def test_synthesize_restates_grounded_figures():
    narrative = ("For Goldman, NSE is $2.37B as of 2026-07-01, and the FX Derivatives sub-limit "
                 "is in HARD breach ($0.31B vs $0.30B).")
    llm = OrchestratorLLM(synthesis=narrative)
    merged = await synthesis.merge(_cross_domain_results(), ["nse-stress", "limmon"],
                                   make_request("Goldman NSE and limit breaches?"),
                                   make_ctx(llm=llm, model="default-model", correlation_id="c",
                                            gateway=SimpleNamespace()), "default-model")
    assert merged.narrative == narrative
    # Provenance is code-derived: both specialists' claims are preserved for the API layer.
    assert {c.source_system for c in merged.claims} == {"madrisk-credit", "lms"}
    assert "---" not in merged.narrative  # one flowing answer, not stitched sections


async def test_synthesize_falls_back_to_sections_on_llm_error():
    merged = await synthesis.merge(_cross_domain_results(), ["nse-stress", "limmon"],
                                   make_request("Goldman NSE and limit breaches?"),
                                   make_ctx(llm=BoomLLM(), model="default-model", correlation_id="c",
                                            gateway=SimpleNamespace()), "default-model")
    # Deterministic sectioned fallback (source-labelled) still produces a grounded, traceable answer.
    assert merged.narrative and "---" in merged.narrative
    assert "MadRisk Credit" in merged.narrative and "LimMon" in merged.narrative
    assert {c.source_system for c in merged.claims} == {"madrisk-credit", "lms"}


# ---- API surface: SSE + agent_models validation ----------------------------

def _stack_up() -> bool:
    try:
        return (httpx.get("http://127.0.0.1:8101/health", timeout=2.0).status_code == 200
                and httpx.get("http://127.0.0.1:8300/health", timeout=2.0).status_code == 200)
    except httpx.HTTPError:
        return False


needs_stack = pytest.mark.skipif(not _stack_up(), reason="stack not running; run `make dev-up`.")


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        name, data = None, None
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line[len("event: "):]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: "):])
        if name:
            events.append((name, data))
    return events


def _api_client_with_scripted_llm():
    from api_app.main import _STATE, app
    from fastapi.testclient import TestClient

    from agents._runtime import GatewayToolClient

    def _tc(cid, name, args):
        return SimpleNamespace(id=cid, type="function",
                               function=SimpleNamespace(name=name, arguments=json.dumps(args)))

    def _msg(content=None, tool_calls=None):
        return SimpleNamespace(content=content, tool_calls=tool_calls)

    class ScriptedLLM:
        def __init__(self, script):
            self._script = list(script)
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

        async def _create(self, **kwargs):
            if not self._script:
                return SimpleNamespace(choices=[SimpleNamespace(
                    message=_msg(content="Grounded narrative."))])
            return SimpleNamespace(choices=[SimpleNamespace(message=self._script.pop(0))])

    _STATE["config"] = SimpleNamespace(openai_model="scripted")
    _STATE["runtime"] = make_runtime(model="scripted", gateway=GatewayToolClient(),
                                     resolver=RegistryResolver(), llm=ScriptedLLM([
        _msg(tool_calls=[_tc("c1", "credit_risk.get_nse",
                             {"counterparty_id": "GS_001_NYC", "as_of_date": "2026-07-01"})]),
        _msg(content="I have the data."),
    ]))
    return TestClient(app)


@needs_stack
def test_sse_stream_ordered_events_then_final():
    client = _api_client_with_scripted_llm()
    with client.stream("POST", "/api/v1/chat/stream",
                       json={"message": "What is our Goldman Sachs NSE utilization?"}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        text = r.read().decode()
    events = _parse_sse(text)
    names = [n for n, _ in events]
    stages = [d["stage"] for _, d in events]
    assert names[-1] == "final" and stages[-1] == "final"
    assert stages[:2] == ["classifying", "resolving_entities"]
    # Specialists run in parallel (P45), so assert the lifecycle rather than a fixed position.
    assert stages[2] == "agent_started" and events[2][1]["agent"] == "nse-stress"
    assert "agent_finished" in stages
    finished = [d for n, d in events if d.get("stage") == "agent_finished"]
    assert [d["agent"] for d in finished] == ["nse-stress"]
    assert all(d["status"] for d in finished)  # outcome always reported
    final = events[-1][1]["response"]
    assert final["provenance"] and final["source_systems"] == ["madrisk-credit"]
    # No secrets in the stream (redaction is a no-op on clean text).
    from chennai_platform.security import redact_text

    assert redact_text(text) == text
    assert "OPENAI_API_KEY" not in text


@needs_stack
def test_disallowed_model_rejected_on_both_endpoints():
    client = _api_client_with_scripted_llm()
    bad = {"message": "hello", "agent_models": {"nse-stress": "gpt-o3-max"}}
    r = client.post("/api/v1/chat", json=bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = client.post("/api/v1/chat/stream", json=bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    # Unknown AGENT name — the model here is allow-listed on purpose, so this isolates the
    # agent-name check rather than passing for the wrong reason.
    r = client.post("/api/v1/chat", json={"message": "hello",
                                          "agent_models": {"not-an-agent": "gpt-5.6-luna"}})
    assert r.status_code == 422

    # P50 regression: the model gpt-5.4-mini replaced is now itself rejected at the boundary.
    # Without this, dropping a model from the allowlist would be untested in either direction.
    for path in ("/api/v1/chat", "/api/v1/chat/stream"):
        r = client.post(path, json={"message": "hello",
                                    "agent_models": {"nse-stress": "gpt-5.4-mini"}})
        assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


@needs_stack
def test_agent_models_reach_orchestrator(monkeypatch):
    from api_app.main import _STATE

    captured: dict = {}

    async def fake_run_turn(request, correlation_id, progress=None):
        captured["agent_models"] = dict(request.agent_models)
        return AgentResult(agent="orchestrator", status=AgentStatus.OK, claims=[], warnings=[],
                           limitations=[], correlation_id=correlation_id, narrative="ok")

    client = _api_client_with_scripted_llm()
    monkeypatch.setattr(_STATE["runtime"], "run_turn", fake_run_turn)
    r = client.post("/api/v1/chat", json={
        "message": "What is our Goldman Sachs NSE utilization?",
        "agent_models": {"nse-stress": "gpt-5.6-luna", "orchestrator": "gpt-5.4-nano"},
    })
    assert r.status_code == 200
    assert captured["agent_models"] == {"nse-stress": "gpt-5.6-luna", "orchestrator": "gpt-5.4-nano"}
