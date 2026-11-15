"""Prompts held as parts (Agent Canvas T1.2): the split must leave every default byte unchanged.

``test_prompt_snapshots.py`` pins the strings sent to the model; this file pins the parts that
compose them, so an override can later replace a part without touching a locked rule.
"""

from __future__ import annotations

import importlib

import pytest

from agents.domain.persona import (
    FORMAT_RULE,
    GREETING_RULE,
    GROUNDING_RULE,
    READ_ONLY_RULE,
    compose_parts,
    locked_rules,
)
from agents.orchestrator import prompts
from agents.roster import ROSTER

MODULES = [info.module for info in ROSTER]


@pytest.mark.parametrize("module_path", MODULES)
def test_parts_compose_to_the_default_prompt(module_path: str) -> None:
    module = importlib.import_module(module_path)
    composed = compose_parts(module.PARTS)
    assert composed == module.SYSTEM_PROMPT == module.build_spec().system_prompt


@pytest.mark.parametrize("module_path", MODULES)
def test_the_spec_carries_its_sections_rules_and_composer(module_path: str) -> None:
    module = importlib.import_module(module_path)
    spec = module.build_spec()
    assert dict(spec.prompt_sections) == {"role": module.PARTS.role, "goal": module.PARTS.goal,
                                          "out_of_scope": module.PARTS.out_of_scope}
    assert spec.locked_rules == locked_rules(module.PARTS)
    assert spec.compose is not None
    assert spec.compose(spec.prompt_sections, ()) == spec.system_prompt


def test_an_extra_instruction_lands_before_the_format_rule() -> None:
    parts = importlib.import_module(MODULES[0]).PARTS
    text = compose_parts(parts, extra=("Answer in one paragraph.",))
    line = "- Answer in one paragraph."
    assert line in text.splitlines()
    assert text.index(f"- {parts.constraints[-1]}") < text.index(line) < text.index(f"- {FORMAT_RULE}")


def test_a_section_override_replaces_only_that_section() -> None:
    parts = importlib.import_module(MODULES[0]).PARTS
    text = compose_parts(parts, {"goal": "A different goal."})
    assert "GOAL: A different goal.\n" in text
    assert parts.goal not in text
    for rule in locked_rules(parts):
        assert f"- {rule}" in text


def test_locked_rules_order() -> None:
    parts = importlib.import_module(MODULES[0]).PARTS
    assert locked_rules(parts) == (GROUNDING_RULE, READ_ONLY_RULE, *parts.constraints,
                                   FORMAT_RULE, GREETING_RULE)


def test_orchestrator_heads_plus_rules_equal_the_exported_prompts() -> None:
    assert prompts.CONVERSATION_PERSONA + prompts.CONVERSATION_RULES == prompts.CONVERSATION_SYSTEM
    assert prompts.SYNTHESIS_STYLE + prompts.SYNTHESIS_RULES == prompts.SYNTHESIS_SYSTEM
    assert prompts.ENRICH_STYLE + prompts.ENRICH_RULES == prompts.ENRICH_SINGLE_SYSTEM


def test_the_editable_conversation_head_has_no_format_field() -> None:
    assert "{" not in prompts.CONVERSATION_PERSONA and "}" not in prompts.CONVERSATION_PERSONA
    assert "{manifest}" in prompts.CONVERSATION_RULES


def test_the_sent_conversation_prompt_is_unchanged() -> None:
    from agents.orchestrator.conversation import _system_prompt

    persona = prompts.conversation_persona(None)
    assert _system_prompt("M", None, persona) == prompts.CONVERSATION_SYSTEM.format(manifest="M")
