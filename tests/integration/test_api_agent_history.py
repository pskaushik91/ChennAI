"""Agent Canvas revision history and revert through the public API (P82, plan T3.1).

No stack, no live model: the runtime is a double and the store is a fresh file per test.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from chennai_platform.contracts import AgentConfigDocument, AgentOverride, PromptOverride
from chennai_platform.shared.config import allowed_models
from fastapi.testclient import TestClient

from agentconfig import AgentConfigStore
from tests._helpers import api_client, make_runtime


class _Gateway:
    async def list_tools(self, agent: str | None = None) -> list[dict]:
        return []

    async def aclose(self) -> None:
        return None


class _BrokenStore:
    def current(self):
        raise ValueError("corrupt")

    def history(self, limit: int = 50):
        raise ValueError("corrupt")

    def get(self, revision: int):
        raise ValueError("corrupt")

    def close(self) -> None:
        return None


@pytest.fixture()
def store(tmp_path: Path):
    s = AgentConfigStore(tmp_path / "cfg.db")
    yield s
    s.close()


def _client(store: Any) -> TestClient:
    runtime = make_runtime(llm=object(), model="scripted-default", gateway=_Gateway())
    return api_client(runtime=runtime, agent_config=store)


def _goal(text: str) -> dict:
    return {"prompt": {"sections": {"goal": text}}}


def _put(client: TestClient, agent: str, override: dict, rev: int):
    r = client.put(f"/api/v1/agents/{agent}", json={"expected_revision": rev, "override": override})
    assert r.status_code == 200, r.text
    return r.json()


def _revert(client: TestClient, revision: int, expected: int):
    return client.post("/api/v1/agents/revert",
                       json={"revision": revision, "expected_revision": expected})


def _saved(body: dict) -> dict[str, Any]:
    return {n["name"]: n["override"] for n in body["nodes"] if n["modified"]}


def test_history_lists_save_reset_and_revert_newest_first(store) -> None:
    client = _client(store)
    _put(client, "limmon", _goal("A."), 0)
    _put(client, "jira", _goal("B."), 1)
    client.delete("/api/v1/agents/limmon", params={"expected_revision": 2})
    assert _revert(client, 1, 3).status_code == 200
    body = client.get("/api/v1/agents/history").json()
    assert body["current_revision"] == 4
    assert [(r["revision"], r["action"], r["agents_changed"]) for r in body["revisions"]] == [
        (4, "revert", ["jira", "limmon"]), (3, "reset", ["limmon"]),
        (2, "save", ["jira"]), (1, "save", ["limmon"])]


def test_an_empty_history_is_revision_zero(store) -> None:
    body = _client(store).get("/api/v1/agents/history").json()
    assert body["current_revision"] == 0 and body["revisions"] == []


def test_a_revision_serves_its_document(store) -> None:
    client = _client(store)
    _put(client, "limmon", _goal("A."), 0)
    body = client.get("/api/v1/agents/history/1").json()
    assert body["info"]["action"] == "save"
    assert body["document"]["agents"]["limmon"]["prompt"]["sections"] == {"goal": "A."}


def test_reverting_to_n_saves_ns_configuration_as_a_new_revision(store) -> None:
    client = _client(store)
    first = _saved(_put(client, "limmon", _goal("A."), 0))
    _put(client, "limmon", _goal("Changed."), 1)
    _put(client, "jira", _goal("B."), 2)
    r = _revert(client, 1, 3)
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 4 and r.json()["adjusted_agents"] == []
    assert _saved(r.json()) == first
    assert store.get(4)[1] == store.get(1)[1]


def test_reverting_to_what_is_already_current_appends_no_revision(store) -> None:
    client = _client(store)
    _put(client, "limmon", _goal("A."), 0)
    r = _revert(client, 1, 1)
    assert r.status_code == 200 and r.json()["revision"] == 1
    assert len(store.history()) == 1


@pytest.mark.parametrize("revision", [0, 7])
def test_an_unknown_revision_is_404(store, revision) -> None:
    client = _client(store)
    _put(client, "limmon", _goal("A."), 0)
    r = client.get(f"/api/v1/agents/history/{revision}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    if revision:
        assert _revert(client, revision, 1).status_code == 404


def test_a_revert_from_a_stale_revision_is_409(store) -> None:
    client = _client(store)
    _put(client, "limmon", _goal("A."), 0)
    _put(client, "limmon", _goal("B."), 1)
    r = _revert(client, 1, 1)
    assert r.status_code == 409 and r.json()["error"]["code"] == "CONFLICT"
    assert len(store.history()) == 2


def test_a_revert_with_writes_switched_off_is_403(store, monkeypatch) -> None:
    store.save(AgentConfigDocument(agents={"limmon": AgentOverride(
        prompt=PromptOverride(sections={"goal": "A."}))}), 0, "save", ["limmon"])
    monkeypatch.setenv("AGENT_CONFIG_WRITABLE", "false")
    client = _client(store)
    assert client.get("/api/v1/agents/history").status_code == 200
    r = _revert(client, 1, 1)
    assert r.status_code == 403 and r.json()["error"]["code"] == "READ_ONLY"


def test_a_revert_drops_what_todays_agents_no_longer_accept(store) -> None:
    model = sorted(allowed_models())[0]
    old = AgentConfigDocument(agents={
        "limmon": AgentOverride(model="model-no-longer-allowed",
                                prompt=PromptOverride(sections={"goal": "Kept.", "gone": "Dropped."})),
        "jira": AgentOverride(model=model),
        "retired-agent": AgentOverride(prompt=PromptOverride(sections={"goal": "Dropped."})),
    })
    store.save(old, 0, "save", ["jira", "limmon", "retired-agent"])
    store.save(AgentConfigDocument(), 1, "reset_all", ["jira", "limmon", "retired-agent"])
    r = _revert(_client(store), 1, 2)
    assert r.status_code == 200, r.text
    assert r.json()["adjusted_agents"] == ["limmon", "retired-agent"]
    saved = _saved(r.json())
    assert set(saved) == {"jira", "limmon"}
    assert saved["limmon"]["model"] is None
    assert saved["limmon"]["prompt"]["sections"] == {"goal": "Kept."}
    assert "Dropped." not in r.text and "gone" not in r.text


def test_an_unreadable_store_is_503_for_history_and_revert() -> None:
    client = _client(_BrokenStore())
    for r in (client.get("/api/v1/agents/history"), client.get("/api/v1/agents/history/1"),
              _revert(client, 1, 0)):
        assert r.status_code == 503 and r.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"
        assert "corrupt" not in r.text


def test_a_revert_keeps_settings_that_still_fit(store) -> None:
    """P83: max tool iterations and on/off survive a revert like any other edit."""
    client = _client(store)
    _put(client, "limmon", {"max_iters": 2, "enabled": False}, 0)
    client.delete("/api/v1/agents", params={"expected_revision": 1})
    r = _revert(client, 1, 2)
    assert r.status_code == 200 and r.json()["adjusted_agents"] == []
    assert _saved(r.json())["limmon"]["max_iters"] == 2
    assert _saved(r.json())["limmon"]["enabled"] is False


def test_a_revert_drops_a_max_iters_past_todays_limit(store) -> None:
    store.save(AgentConfigDocument(agents={"limmon": AgentOverride(max_iters=20, enabled=False)}),
               0, "save", ["limmon"])
    r = _revert(_client(store), 1, 1)
    assert r.json()["adjusted_agents"] == ["limmon"]
    assert _saved(r.json())["limmon"]["max_iters"] is None
    assert _saved(r.json())["limmon"]["enabled"] is False
