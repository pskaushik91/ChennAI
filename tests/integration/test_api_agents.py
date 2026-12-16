"""``GET /api/v1/agents`` — the Agent Canvas read route (T1.4)."""

from __future__ import annotations

from typing import Any

import pytest
from api_app.main import create_app
from chennai_platform.contracts import AgentCanvasResponse
from chennai_platform.shared.config import allowed_models
from fastapi.testclient import TestClient

from agents.load import load_agent_module
from tests._helpers import api_client, make_runtime


class _FakeGateway:
    async def list_tools(self, agent: str | None = None) -> list[dict[str, Any]]:
        spec = load_agent_module(agent).build_spec()
        return [{"name": n, "description": f"Fetches {n}."} for n in spec.gateway_tool_names]


@pytest.fixture()
def client(tmp_path) -> TestClient:
    from agentconfig import AgentConfigStore

    store = AgentConfigStore(tmp_path / "canvas.db")
    yield api_client(runtime=make_runtime(llm=object(), model="scripted", gateway=_FakeGateway()),
                     agent_config=store)
    store.close()


def test_the_canvas_lists_eight_agents_with_nothing_saved(client: TestClient) -> None:
    r = client.get("/api/v1/agents", headers={"X-Correlation-ID": "canvas-1"})
    assert r.status_code == 200
    assert r.headers["X-Correlation-ID"] == "canvas-1"
    body = AgentCanvasResponse.model_validate(r.json())
    assert len(body.nodes) == 8
    assert body.revision == 0 and body.writable is True and body.store_available is True
    assert body.selectable_models == sorted(allowed_models())
    assert body.correlation_id == "canvas-1"
    assert all(n.override is None and not n.modified for n in body.nodes)


def test_an_unconfigured_api_is_503_with_the_error_envelope(monkeypatch, tmp_path) -> None:
    import chennai_platform.shared.config as config

    monkeypatch.setattr(config, "_ENV_PATH", tmp_path / "absent.env")
    for var in ("OPENAI_API_KEY", "OPENAI_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("CHAT_MEMORY_DB", str(tmp_path / "chat_memory.db"))
    r = TestClient(create_app()).get("/api/v1/agents")
    assert r.status_code == 503
    error = r.json()["error"]
    assert error["code"] == "UPSTREAM_UNAVAILABLE" and error["correlation_id"]


class _BadListingGateway:
    async def list_tools(self, agent: str | None = None) -> list[dict[str, Any]]:
        return [{"description": "no name"}, {"name": "limits.get_breaches"}]


def test_a_malformed_tool_listing_still_serves_the_canvas() -> None:
    client = api_client(runtime=make_runtime(llm=object(), model="scripted",
                                             gateway=_BadListingGateway()))
    assert client.get("/api/v1/agents").status_code == 200


def test_a_failing_describe_is_an_error_envelope_not_a_trace(monkeypatch, client) -> None:
    import api_app.routes.agents as route

    async def broken(_runtime: Any) -> list:
        raise ImportError("secret detail /path/to/module")

    monkeypatch.setattr(route, "describe_agents", broken)
    r = client.get("/api/v1/agents")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret detail" not in r.text and "ImportError" not in r.text
