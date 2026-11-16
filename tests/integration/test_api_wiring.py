"""The API's wiring (refactor plan T6.1): state on ``app.state``, built lazily, never at import.

- An unconfigured API still answers. ``/chat`` and the stream's ``final`` event carry a sanitized
  ``INTERNAL_ERROR``; ``/models`` lists the selectable models; ``/ready`` reports 503. These pin what
  ``main.py`` did before the split, so the move cannot turn a sanitized answer into a bare 500.
- BUG-2: ``/ready`` probes the runtime's own gateway client and builds no new one per call.
- BUG-12: a failed readiness probe logs its exception type.
"""

from __future__ import annotations

import json
import logging

import pytest
from api_app.main import create_app
from fastapi.testclient import TestClient

import agents.public
from tests._helpers import api_client, make_runtime


@pytest.fixture()
def unconfigured(monkeypatch, tmp_path):
    """No LLM config anywhere: no env key and no .env file, so ``load_config`` raises."""
    import chennai_platform.shared.config as config

    monkeypatch.setattr(config, "_ENV_PATH", tmp_path / "absent.env")
    for var in ("OPENAI_API_KEY", "OPENAI_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("CHAT_MEMORY_DB", str(tmp_path / "chat_memory.db"))
    return TestClient(create_app())


def test_unconfigured_chat_is_a_sanitized_internal_error(unconfigured):
    r = unconfigured.post("/api/v1/chat", json={"message": "hello"})
    assert r.status_code == 200
    assert r.json()["error_state"]["code"] == "INTERNAL_ERROR"


def test_unconfigured_stream_ends_with_a_sanitized_final_event(unconfigured):
    with unconfigured.stream("POST", "/api/v1/chat/stream", json={"message": "hello"}) as r:
        assert r.status_code == 200
        text = r.read().decode()
    finals = [json.loads(line[len("data: "):]) for line in text.splitlines()
              if line.startswith("data: ") and '"stage":"final"' in line.replace(" ", "")]
    assert len(finals) == 1
    assert finals[0]["response"]["error_state"]["code"] == "INTERNAL_ERROR"


def test_unconfigured_models_still_lists_the_selectable_set(unconfigured):
    r = unconfigured.get("/api/v1/models")
    assert r.status_code == 200
    assert r.json()["selectable"]
    assert r.json()["evaluator_model"] is None


def test_unconfigured_ready_is_503_with_config_and_gateway_false(unconfigured):
    r = unconfigured.get("/ready")
    assert r.status_code == 503
    checks = r.json()["checks"]
    assert checks["config"] is False and checks["gateway"] is False


class _Gateway:
    def __init__(self, up: bool = True) -> None:
        self.up = up
        self.calls = 0

    async def list_tools(self, agent):
        self.calls += 1
        if not self.up:
            raise ConnectionError("gateway down")
        return []


def test_ready_builds_no_gateway_client_per_probe(monkeypatch, tmp_path):
    """BUG-2, through the real ``build_runtime``: one client at build, none per ``/ready``."""
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")  # load_config needs one; never used
    monkeypatch.setenv("CHAT_MEMORY_DB", str(tmp_path / "chat_memory.db"))
    gateway, built = _Gateway(), []

    def counting_factory(settings=None):
        built.append(1)
        return gateway

    monkeypatch.setattr(agents.public, "make_gateway_client", counting_factory)
    app = create_app()
    client = TestClient(app)
    try:
        for _ in range(2):
            assert client.get("/ready").json()["checks"]["gateway"] is True
        assert len(built) == 1
        assert gateway.calls == 2
    finally:
        # The real ConversationMemory keeps a libSQL background thread (memory/CLAUDE.md).
        app.state.chennai.memory.close()


def test_failed_ready_probe_logs_its_exception_type(caplog):
    """BUG-12: a probe that raises reports False AND says why, by type only."""
    client = api_client(runtime=make_runtime(llm=None, model="m", gateway=_Gateway(up=False)))
    with caplog.at_level(logging.INFO):
        assert client.get("/ready").json()["checks"]["gateway"] is False
    assert "ConnectionError" in caplog.text
    assert "gateway down" not in caplog.text


class _Memory:
    """Recording memory double: what the chat turn stored, and the context it serves back."""

    def __init__(self, raises: bool = False) -> None:
        self.raises = raises
        self.turns: list[tuple] = []

    def add_turn(self, conversation_id, role, text, entities=None, facts=None):
        if self.raises:
            raise RuntimeError("libsql locked at /secret/path")
        self.turns.append((conversation_id, role, text, entities, facts))

    def context(self, conversation_id):
        return "User: earlier turn about Goldman"


def _runtime_recording_requests(seen: list) -> object:
    from chennai_platform.contracts import AgentResult, AgentStatus

    from agents._runtime import RegistryResolver

    runtime = make_runtime(llm=None, model="m", gateway=_Gateway(), resolver=RegistryResolver())

    async def run_turn(request, correlation_id, progress=None, *, evaluate=True):
        seen.append(request)
        return AgentResult(agent="orchestrator", status=AgentStatus.OK, claims=[], warnings=[],
                           limitations=[], correlation_id=correlation_id, narrative="the answer")

    runtime.run_turn = run_turn
    return runtime


def test_a_turn_remembers_the_question_its_entities_and_the_reply():
    """P16: user turn (with linked entities) → memory context into the agents → reply stored."""
    memory, seen = _Memory(), []
    client = api_client(runtime=_runtime_recording_requests(seen), memory=memory)
    r = client.post("/api/v1/chat", json={"message": "What is Goldman Sachs NSE?",
                                          "conversation_id": "conv-1"})
    assert r.status_code == 200 and r.json()["message_markdown"] == "the answer"
    (cid, role, text, entities, facts), reply = memory.turns
    assert (cid, role, text) == ("conv-1", "user", "What is Goldman Sachs NSE?")
    assert [e["counterparty_id"] for e in entities] == ["GS_001_NYC"]
    assert facts == []                       # no first-person cue, so no extraction call
    assert seen[0].memory_context == "User: earlier turn about Goldman"
    assert reply[:3] == ("conv-1", "assistant", "the answer")


def test_a_failing_memory_never_blocks_the_answer(caplog):
    seen: list = []
    client = api_client(runtime=_runtime_recording_requests(seen), memory=_Memory(raises=True))
    with caplog.at_level(logging.INFO):
        r = client.post("/api/v1/chat", json={"message": "What is Goldman Sachs NSE?"})
    assert r.status_code == 200 and r.json()["message_markdown"] == "the answer"
    assert r.json()["error_state"] is None
    assert seen[0].memory_context is None
    assert "memory skipped: RuntimeError" in caplog.text
    assert "/secret/path" not in caplog.text
