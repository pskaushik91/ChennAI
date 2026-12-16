"""Switching the grounding evaluator off through the saved agent configuration (P83, plan T4.3).

The orchestrator's pipeline is stubbed to one grounded result, so each test isolates the audit:
whether it ran, whether the stream announced it, and what the answer's config stamp says.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from chennai_platform.contracts import (
    AgentResult,
    AgentStatus,
    Claim,
    DataQuality,
    ToolCallRecord,
)
from fastapi.testclient import TestClient

import agents.orchestrator.orchestrator as orch
from agentconfig import AgentConfigStore
from agents.evaluator import EvaluatorDeps
from tests._helpers import api_client, make_runtime

_CLAIM = Claim(text="x", source_system="madrisk-credit", tool="credit_risk.get_nse",
               as_of_date="2026-03-31", data_quality=DataQuality.COMPLETE)
_CALL = ToolCallRecord(agent="nse-stress", tool="credit_risk.get_nse",
                       arguments={"counterparty_id": "CP-1"}, ok=True)


class _VerdictLLM:
    def __init__(self) -> None:
        self.called = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.called += 1
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content='{"arguments_match_question":true,"detail":"d","reason":"ok"}'))])


class _Gateway:
    async def list_tools(self, agent: str | None = None) -> list[dict]:
        return []

    async def aclose(self) -> None:
        return None


@pytest.fixture()
def store(tmp_path: Path):
    s = AgentConfigStore(tmp_path / "cfg.db")
    yield s
    s.close()


@pytest.fixture()
def client(store, monkeypatch) -> tuple[TestClient, _VerdictLLM]:
    async def grounded(t):
        return AgentResult(agent="orchestrator", status=AgentStatus.OK, correlation_id="c",
                           narrative="n", claims=[_CLAIM], tool_calls=[_CALL])

    monkeypatch.setattr(orch, "_orchestrate", grounded)
    verdict = _VerdictLLM()
    runtime = make_runtime(llm=object(), model="m", gateway=_Gateway(),
                           evaluator=EvaluatorDeps(llm=verdict, model="audit-m", timeout=5))
    return api_client(runtime=runtime, agent_config=store), verdict


def _switch(client: TestClient, enabled: bool) -> None:
    rev = client.get("/api/v1/agents").json()["revision"]
    r = client.put("/api/v1/agents/evaluator",
                   json={"expected_revision": rev, "override": {"enabled": enabled}})
    assert r.status_code == 200, r.text


def _stream(client: TestClient) -> tuple[list[str], dict]:
    with client.stream("POST", "/api/v1/chat/stream", json={"message": "NSE for CP-1"}) as r:
        events = [json.loads(line[len("data: "):]) for line in r.read().decode().splitlines()
                  if line.startswith("data: ")]
    return [e["stage"] for e in events], events[-1]["response"]


def test_switched_off_there_is_no_verdict_no_evaluating_stage_and_the_stamp_says_so(client) -> None:
    c, verdict = client
    _switch(c, False)
    stages, response = _stream(c)
    assert "evaluating" not in stages and stages[-1] == "final"
    assert response["evaluation"] is None and verdict.called == 0
    assert response["agent_config"]["evaluator_disabled"] is True
    assert response["agent_config"]["edited_agents"] == []


def test_switched_back_on_the_verdict_returns(client) -> None:
    c, verdict = client
    _switch(c, False)
    _switch(c, True)
    stages, response = _stream(c)
    assert "evaluating" in stages and verdict.called == 1
    assert response["evaluation"]["status"] == "GROUNDED"
    assert response["agent_config"] is None


def test_the_canvas_shows_the_evaluator_switchable_only_when_configured(client, store) -> None:
    c, _ = client
    node = next(n for n in c.get("/api/v1/agents").json()["nodes"] if n["name"] == "evaluator")
    assert node["enabled_editable"] is True and node["max_iters_limit"] is None
