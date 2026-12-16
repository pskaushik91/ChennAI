"""``agents.public.describe_agents`` — what the Agent Canvas shows about each agent (T1.3)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from agents.load import load_agent_module
from agents.public import describe_agents
from agents.roster import ROSTER
from tests._helpers import make_runtime

pytestmark = pytest.mark.anyio

MODEL = "scripted-model"


class _FakeGateway:
    """Lists each agent's scope with a two-sentence description per tool."""

    def __init__(self) -> None:
        self.calls: list[str | None] = []

    async def list_tools(self, agent: str | None = None) -> list[dict[str, Any]]:
        self.calls.append(agent)
        spec = load_agent_module(agent).build_spec()
        return [{"name": n, "description": f"Fetches {n}. Do NOT use for anything else.",
                 "input_schema": {}} for n in spec.gateway_tool_names]


class _DownGateway:
    async def list_tools(self, agent: str | None = None) -> list[dict[str, Any]]:
        raise ConnectionError("gateway down")


def _runtime(gateway: Any, evaluator: Any = None) -> Any:
    return make_runtime(llm=object(), model=MODEL, gateway=gateway, evaluator=evaluator)


async def test_eight_nodes_in_order() -> None:
    nodes = await describe_agents(_runtime(_FakeGateway()))
    assert [n.name for n in nodes] == ["orchestrator", *(i.name for i in ROSTER), "evaluator"]
    assert [n.kind for n in nodes] == ["orchestrator", *["specialist"] * 6, "evaluator"]


async def test_specialist_tools_follow_the_spec_and_carry_first_sentences() -> None:
    nodes = {n.name: n for n in await describe_agents(_runtime(_FakeGateway()))}
    for info in ROSTER:
        spec = load_agent_module(info.name).build_spec()
        node = nodes[info.name]
        gateway = [t for t in node.tools if t.kind == "gateway"]
        assert [t.name for t in gateway] == list(spec.gateway_tool_names)
        assert all(t.description == f"Fetches {t.name}." and t.source_system for t in gateway)
        assert {t.name for t in node.tools if t.kind == "runtime"} == {"resolve_counterparty",
                                                                        "calculate"}
        assert node.default_model == MODEL and node.model_editable
        assert [s.id for s in node.prompt_sections] == ["role", "goal", "out_of_scope"]
        assert all(s.editable for s in node.prompt_sections)
        assert node.locked_rules == list(spec.locked_rules)
        assert node.max_extra_instructions == 5 and node.max_iters == spec.max_iters


async def test_a_down_gateway_still_yields_tool_names() -> None:
    nodes = {n.name: n for n in await describe_agents(_runtime(_DownGateway()))}
    limmon = nodes["limmon"]
    names = [t.name for t in limmon.tools if t.kind == "gateway"]
    assert names == list(load_agent_module("limmon").build_spec().gateway_tool_names)
    assert all(t.description is None for t in limmon.tools if t.kind == "gateway")


async def test_orchestrator_router_is_view_only_and_tools_are_knowledge() -> None:
    orch = (await describe_agents(_runtime(_FakeGateway())))[0]
    editable = {s.id: s.editable for s in orch.prompt_sections}
    assert editable == {"conversation": True, "synthesis": True, "enrich": True, "router": False}
    assert len(orch.locked_rules) == 3
    assert orch.tools and all(t.kind == "knowledge" for t in orch.tools)
    assert "atlatica_get_lineage" in {t.name for t in orch.tools}


async def test_unconfigured_evaluator_is_view_only() -> None:
    evaluator = (await describe_agents(_runtime(_FakeGateway())))[-1]
    assert evaluator.default_model is None and not evaluator.model_editable
    assert "not configured" in evaluator.purpose.lower()
    assert [s.editable for s in evaluator.prompt_sections] == [False]
    assert evaluator.tools == []


async def test_configured_evaluator_names_its_model() -> None:
    deps = SimpleNamespace(model="audit-model")
    evaluator = (await describe_agents(_runtime(_FakeGateway(), evaluator=deps)))[-1]
    assert evaluator.default_model == "audit-model" and not evaluator.model_editable


async def test_no_node_carries_a_key_or_base_url() -> None:
    from chennai_platform.shared.config import load_config

    try:
        config = load_config()
    except Exception:  # noqa: BLE001 — no .env in this environment: nothing to leak
        pytest.skip("no LLM configuration to check against")
    secrets = [v for v in (config.openai_api_key, getattr(config, "openai_base_url", None)) if v]
    dumped = "".join(n.model_dump_json() for n in await describe_agents(_runtime(_FakeGateway())))
    assert secrets and not any(s in dumped for s in secrets)
