"""Agent Canvas contract models (AGENT_CANVAS_IMPLEMENTATION_PLAN.md §3, T1.1)."""

from __future__ import annotations

import pytest
from chennai_platform.contracts import (
    AgentCanvasResponse,
    AgentNode,
    AgentOverride,
    PromptSection,
    ToolInfo,
)
from pydantic import ValidationError


def _node(**changes: object) -> AgentNode:
    fields: dict[str, object] = {
        "name": "limmon",
        "label": "LimMon Limits",
        "kind": "specialist",
        "purpose": "Limits and breaches.",
        "default_model": "model-a",
        "model_editable": True,
        "prompt_sections": [
            PromptSection(id="role", label="Role", text="You are…", editable=True, max_chars=200)
        ],
        "locked_rules": ["Never approve a limit change."],
        "max_extra_instructions": 5,
        "tools": [ToolInfo(name="limits.get_breaches", kind="gateway", source_system="LimMon")],
        "keywords": ["limit"],
        "max_iters": 4,
        "timeout_seconds": 90.0,
    }
    fields.update(changes)
    return AgentNode.model_validate(fields)


def test_an_empty_override_dumps_every_field_as_none() -> None:
    assert AgentOverride().model_dump() == {
        "model": None,
        "prompt": None,
        "max_iters": None,
        "enabled": None,
    }


def test_the_canvas_response_round_trips() -> None:
    canvas = AgentCanvasResponse(
        revision=0,
        writable=False,
        store_available=True,
        selectable_models=["model-a"],
        nodes=[_node()],
        correlation_id="c-1",
    )
    assert AgentCanvasResponse.model_validate_json(canvas.model_dump_json()) == canvas


def test_an_unknown_node_kind_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _node(kind="supervisor")


def test_a_chat_response_without_agent_config_still_validates() -> None:
    from chennai_platform.contracts import ChatResponse

    r = ChatResponse.model_validate({"message_markdown": "hi", "correlation_id": "c"})
    assert r.agent_config is None


def test_an_update_requires_expected_revision() -> None:
    from chennai_platform.contracts import AgentConfigUpdate

    with pytest.raises(ValidationError):
        AgentConfigUpdate.model_validate({"override": {}})
    assert AgentConfigUpdate.model_validate({"expected_revision": 3, "override": {}}).expected_revision == 3
