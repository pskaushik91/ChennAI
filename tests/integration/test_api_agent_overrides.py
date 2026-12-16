"""Saving, validating and applying Agent Canvas edits through the public API (P81, plan T2.4).

No stack, no live model: a recording LLM answers every call with plain text, so routing falls back
to keywords and each test reads the system prompt the agents actually sent.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from chennai_platform.contracts import AgentConfigDocument, AgentOverride
from chennai_platform.shared.config import allowed_models
from fastapi.testclient import TestClient

from agentconfig import AgentConfigStore
from agents.load import load_agent_module
from tests._helpers import api_client, make_runtime

DEFAULT_MODEL = "scripted-default"
LIMMON_QUESTION = "Which counterparties are in breach of their limits?"


class _RecordingLLM:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        msg = SimpleNamespace(content="ok", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    def system_starting(self, prefix: str) -> dict[str, Any]:
        return next(c for c in self.calls if c["messages"][0]["content"].startswith(prefix))


class _Gateway:
    async def list_tools(self, agent: str | None = None) -> list[dict]:
        return []

    async def aclose(self) -> None:
        return None


class _BrokenStore:
    def current(self):
        raise ValueError("corrupt")

    def save(self, *a, **k):
        raise AssertionError("must not save")

    def close(self) -> None:
        return None


@pytest.fixture()
def store(tmp_path: Path):
    s = AgentConfigStore(tmp_path / "cfg.db")
    yield s
    s.close()


def _client(store: Any, llm: _RecordingLLM | None = None) -> tuple[TestClient, _RecordingLLM]:
    llm = llm or _RecordingLLM()
    runtime = make_runtime(llm=llm, model=DEFAULT_MODEL, gateway=_Gateway())
    return api_client(runtime=runtime, agent_config=store), llm


def _put(client: TestClient, agent: str, override: dict, rev: int = 0):
    return client.put(f"/api/v1/agents/{agent}", json={"expected_revision": rev, "override": override})


def _goal(text: str) -> dict:
    return {"prompt": {"sections": {"goal": text}}}


def _limmon_prefix() -> str:
    return load_agent_module("limmon").build_spec().system_prompt.split("\n")[0]


def test_a_save_shows_on_the_canvas(store) -> None:
    client, _ = _client(store)
    r = _put(client, "limmon", _goal("A shorter goal."))
    assert r.status_code == 200, r.text
    body = r.json()
    limmon = next(n for n in body["nodes"] if n["name"] == "limmon")
    assert body["revision"] == 1 and limmon["modified"] is True
    assert limmon["override"]["prompt"]["sections"] == {"goal": "A shorter goal."}


def test_the_next_turn_carries_the_edit_and_the_stamp(store) -> None:
    client, llm = _client(store)
    assert _put(client, "limmon", _goal("A shorter goal.")).status_code == 200
    r = client.post("/api/v1/chat", json={"message": LIMMON_QUESTION})
    sent = llm.system_starting(_limmon_prefix())["messages"][0]["content"]
    assert "GOAL: A shorter goal.\n" in sent
    for rule in load_agent_module("limmon").build_spec().locked_rules:
        assert f"- {rule}" in sent
    assert r.json()["agent_config"] == {"revision": 1, "edited_agents": ["limmon"],
                                        "evaluator_disabled": False}


def test_a_turn_with_no_relevant_edit_has_no_stamp(store) -> None:
    client, _ = _client(store)
    assert _put(client, "jira", _goal("Tickets only.")).status_code == 200
    r = client.post("/api/v1/chat", json={"message": LIMMON_QUESTION})
    assert r.json()["agent_config"] is None


def test_a_saved_model_later_removed_falls_back_and_shows_on_the_canvas(store) -> None:
    store.save(AgentConfigDocument(agents={"limmon": AgentOverride(model="model-no-longer-allowed")}),
               0, "save", ["limmon"])
    client, llm = _client(store)
    r = client.post("/api/v1/chat", json={"message": LIMMON_QUESTION})
    assert r.status_code == 200 and r.json()["error_state"] is None
    assert llm.system_starting(_limmon_prefix())["model"] == DEFAULT_MODEL
    assert r.json()["agent_config"] is None
    limmon = next(n for n in client.get("/api/v1/agents").json()["nodes"] if n["name"] == "limmon")
    assert limmon["override"]["model"] == "model-no-longer-allowed"


def test_a_saved_allowed_model_is_used(store) -> None:
    model = sorted(allowed_models())[0]
    client, llm = _client(store)
    assert _put(client, "limmon", {"model": model}).status_code == 200
    client.post("/api/v1/chat", json={"message": LIMMON_QUESTION})
    assert llm.system_starting(_limmon_prefix())["model"] == model


def test_two_people_saving_at_once_the_second_gets_409_and_can_retry(store) -> None:
    client, _ = _client(store)
    assert _put(client, "limmon", _goal("First."), rev=0).status_code == 200
    late = _put(client, "limmon", _goal("Second."), rev=0)
    assert late.status_code == 409 and late.json()["error"]["code"] == "CONFLICT"
    assert "Second." not in late.text
    fresh = client.get("/api/v1/agents").json()["revision"]
    assert _put(client, "limmon", _goal("Second."), rev=fresh).status_code == 200


def test_an_unreadable_store_answers_on_defaults_and_refuses_saves() -> None:
    client, llm = _client(_BrokenStore())
    r = client.post("/api/v1/chat", json={"message": LIMMON_QUESTION})
    assert r.status_code == 200 and r.json()["agent_config"] is None
    spec = load_agent_module("limmon").build_spec()
    assert llm.system_starting(_limmon_prefix())["messages"][0]["content"].startswith(spec.system_prompt)
    assert client.get("/api/v1/agents").json()["store_available"] is False
    refused = _put(client, "limmon", _goal("x"))
    assert refused.status_code == 503 and refused.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"


@pytest.mark.parametrize("override, fragment", [
    (_goal("   "), "empty"),
    (_goal("x" * 901), "901"),
    ({"prompt": {"sections": {"tone": "Formal."}}}, "unknown section"),
    (_goal("Bell\x07 rings."), "control"),
    (_goal("Bell\u202e rings."), "invisible"),                                # bidi override
    (_goal("Bell\u200b rings."), "invisible"),                                # zero-width space
    ({"prompt": {"extra_instructions": ["Bell\u2066 rings."]}}, "invisible"),  # bidi isolate
    ({"prompt": {"extra_instructions": ["One."] * 6}}, "at most 5"),
    ({"prompt": {"extra_instructions": ["y" * 241]}}, "241"),
    ({"model": "not-a-model"}, "allowed"),
    ({"max_iters": 0}, "between 1 and 8"),
    ({"max_iters": 9}, "between 1 and 8"),
])
def test_bad_input_is_422_without_echoing_it(store, override, fragment) -> None:
    client, _ = _client(store)
    r = _put(client, "limmon", override)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert fragment in r.json()["error"]["message"]
    assert "Bell" not in r.text and "xxxxxxxx" not in r.text and "yyyyyyyy" not in r.text


def test_a_section_equal_to_its_default_is_not_an_override(store) -> None:
    client, _ = _client(store)
    default_goal = load_agent_module("limmon").build_spec().prompt_sections["goal"]
    body = _put(client, "limmon", _goal("  " + default_goal + "  ")).json()
    limmon = next(n for n in body["nodes"] if n["name"] == "limmon")
    assert limmon["modified"] is False and limmon["override"] is None


def test_reset_one_and_reset_all(store) -> None:
    client, _ = _client(store)
    _put(client, "limmon", _goal("A."), rev=0)
    _put(client, "jira", _goal("B."), rev=1)
    one = client.delete("/api/v1/agents/limmon", params={"expected_revision": 2}).json()
    assert {n["name"] for n in one["nodes"] if n["modified"]} == {"jira"}
    every = client.delete("/api/v1/agents", params={"expected_revision": 3}).json()
    assert every["revision"] == 4 and not any(n["modified"] for n in every["nodes"])


def test_a_write_that_changes_nothing_appends_no_revision(store) -> None:
    """Reset of an untouched agent, reset-all on an empty configuration and a save equal to what
    is stored leave the history alone — its 50 rows are for real changes."""
    client, _ = _client(store)
    assert client.delete("/api/v1/agents", params={"expected_revision": 0}).json()["revision"] == 0
    assert client.delete("/api/v1/agents/limmon", params={"expected_revision": 0}).json()["revision"] == 0
    default_goal = load_agent_module("limmon").build_spec().prompt_sections["goal"]
    assert _put(client, "limmon", _goal(default_goal)).json()["revision"] == 0
    assert _put(client, "limmon", _goal("A.")).json()["revision"] == 1
    again = _put(client, "limmon", _goal("A."), rev=1)
    assert again.status_code == 200 and again.json()["revision"] == 1
    assert [r.revision for r in store.history()] == [1]


def test_a_stale_write_that_changes_nothing_is_still_409(store) -> None:
    client, _ = _client(store)
    _put(client, "limmon", _goal("A."))
    assert _put(client, "limmon", _goal("A."), rev=0).status_code == 409
    assert client.delete("/api/v1/agents/jira", params={"expected_revision": 0}).status_code == 409
    assert len(store.history()) == 1


def test_writes_switched_off_are_403_and_the_canvas_says_so(store, monkeypatch) -> None:
    monkeypatch.setenv("AGENT_CONFIG_WRITABLE", "false")
    client, _ = _client(store)
    assert client.get("/api/v1/agents").json()["writable"] is False
    r = _put(client, "limmon", _goal("A."))
    assert r.status_code == 403 and r.json()["error"]["code"] == "READ_ONLY"
    assert client.delete("/api/v1/agents", params={"expected_revision": 0}).status_code == 403


def test_an_unknown_agent_cannot_be_edited(store) -> None:
    client, _ = _client(store)
    assert _put(client, "no-such-agent", {}).status_code == 422


@pytest.mark.parametrize("override", [
    {"model": "anything"}, {"prompt": {"sections": {"system": "x"}}}, {"max_iters": 2},
    {"enabled": False},  # this runtime has no evaluator configured, so there is nothing to switch
])
def test_the_evaluator_accepts_nothing_but_on_off_when_configured(store, override) -> None:
    client, _ = _client(store)
    assert _put(client, "evaluator", override).status_code == 422


def test_a_brace_in_the_orchestrator_persona_still_answers(store) -> None:
    client, llm = _client(store)
    edit = {"prompt": {"sections": {"conversation": "You are ChennAI {not_a_field}."}}}
    assert _put(client, "orchestrator", edit).status_code == 200
    r = client.post("/api/v1/chat", json={"message": "hello there"})
    assert r.status_code == 200 and r.json()["error_state"] is None
    assert r.json()["agent_config"]["edited_agents"] == ["orchestrator"]
    sent = llm.system_starting("You are ChennAI {not_a_field}.")["messages"][0]["content"]
    assert "{manifest}" not in sent


def test_an_unknown_section_key_is_never_echoed(store) -> None:
    client, _ = _client(store)
    r = _put(client, "limmon", {"prompt": {"sections": {"SECRET-PROMPT-TEXT": "x"}}})
    assert r.status_code == 422 and "SECRET-PROMPT-TEXT" not in r.text


def test_max_iters_is_saved_sparsely_and_only_on_specialists(store) -> None:
    """P83: 1–8 on a specialist; its default is "not overridden"; the orchestrator has no loop."""
    client, _ = _client(store)
    default = load_agent_module("limmon").build_spec().max_iters
    body = _put(client, "limmon", {"max_iters": default}).json()
    assert next(n for n in body["nodes"] if n["name"] == "limmon")["override"] is None
    body = _put(client, "limmon", {"max_iters": 2}, rev=body["revision"]).json()
    limmon = next(n for n in body["nodes"] if n["name"] == "limmon")
    assert limmon["override"]["max_iters"] == 2 and limmon["max_iters_limit"] == 8
    r = _put(client, "orchestrator", {"max_iters": 2}, rev=body["revision"])
    assert r.status_code == 422 and "max tool iterations" in r.json()["error"]["message"]


def test_a_specialist_can_be_switched_off_but_not_the_orchestrator(store) -> None:
    """P83: only "off" is stored; on is the default."""
    client, _ = _client(store)
    body = _put(client, "limmon", {"enabled": True}).json()
    assert next(n for n in body["nodes"] if n["name"] == "limmon")["override"] is None
    body = _put(client, "limmon", {"enabled": False}, rev=body["revision"]).json()
    assert next(n for n in body["nodes"] if n["name"] == "limmon")["override"]["enabled"] is False
    r = _put(client, "orchestrator", {"enabled": False}, rev=body["revision"])
    assert r.status_code == 422 and "cannot be switched off" in r.json()["error"]["message"]


def test_a_switched_off_specialist_answers_with_a_limitation_and_a_stamp(store) -> None:
    client, llm = _client(store)
    _put(client, "limmon", {"enabled": False})
    r = client.post("/api/v1/chat", json={"message": LIMMON_QUESTION}).json()
    assert "switched off in the agent configuration" in r["error_state"]["message"]
    assert r["agent_config"]["edited_agents"] == ["limmon"]
    assert not any(c["messages"][0]["content"].startswith(_limmon_prefix()) for c in llm.calls)
