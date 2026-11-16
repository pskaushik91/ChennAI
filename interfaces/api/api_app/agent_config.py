"""Saved Agent Canvas edits at the API boundary (P81): load once per turn, validate, stamp.

The store (``agentconfig/``) validates nothing and the agents read no store, so this module is
where an edit is checked against what each agent accepts — the ``AgentNode`` that
``agents.public.describe_agents`` serves — and where a saved configuration becomes the
``TurnRequest.overrides`` of one turn. Before a revert it fits an old revision to today's agents
(P82). Nothing here ever logs or echoes prompt text: error messages name the agent, the section id
and lengths only.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from chennai_platform.contracts import (
    AgentConfigDocument,
    AgentConfigStamp,
    AgentNode,
    AgentOverride,
    AgentResult,
    PromptOverride,
)
from chennai_platform.observability import get_logger
from chennai_platform.shared.config import allowed_models

from agents.public import EVALUATOR, ORCHESTRATOR
from api_app.deps import AppState

logger = get_logger("chennai-api")

# Refused in saved text: control characters (Cc) other than a newline — tabs included, they render
# unpredictably in a prompt — and invisible formatting characters (Cf): zero-width and bidi-override
# code points would let an instruction reach the model that nobody reading the canvas can see.
_UNSEEN_CATEGORIES = frozenset({"Cc", "Cf"})
_WHITESPACE_RUN = re.compile(r"\s+")


class AgentConfigError(ValueError):
    """An edit the node does not accept. The message never contains the submitted text."""


@dataclass(frozen=True)
class Snapshot:
    revision: int
    document: AgentConfigDocument
    available: bool


def load_snapshot(state: AppState, correlation_id: str) -> Snapshot:
    """The current saved configuration; code defaults (revision 0) when the store is missing,
    unreadable or corrupt — a broken store must never stop an answer."""
    if state.agent_config is None:
        return Snapshot(0, AgentConfigDocument(), available=False)
    try:
        revision, document = state.agent_config.current()
    except Exception as e:  # noqa: BLE001
        logger.info("agent config unreadable: %s", type(e).__name__,
                    extra={"correlation_id": correlation_id})
        return Snapshot(0, AgentConfigDocument(), available=False)
    return Snapshot(revision, document, available=True)


def is_empty(override: AgentOverride | None) -> bool:
    if override is None:
        return True
    prompt = override.prompt
    has_prompt = prompt is not None and bool(prompt.sections or prompt.extra_instructions)
    return not (has_prompt or override.model or override.max_iters is not None
                or override.enabled is not None)


def effective_overrides(snapshot: Snapshot) -> dict[str, AgentOverride]:
    """What a turn runs under: a saved model no longer in ``[selectable].models`` falls back to
    the default rather than failing the turn. Never raises."""
    allowed = allowed_models()
    out: dict[str, AgentOverride] = {}
    for agent, override in snapshot.document.agents.items():
        if override.model is not None and override.model not in allowed:
            override = override.model_copy(update={"model": None})
        if not is_empty(override):
            out[agent] = override
    return out


def _has_unseen(text: str) -> bool:
    return any(ch != "\n" and unicodedata.category(ch) in _UNSEEN_CATEGORIES for ch in text)


def _clean(text: str, *, collapse: bool, what: str) -> str:
    if _has_unseen(text):
        raise AgentConfigError(f"{what} contains a control or invisible formatting character.")
    text = text.strip()
    if not text:
        raise AgentConfigError(f"{what} is empty; use Restore default instead.")
    return _WHITESPACE_RUN.sub(" ", text) if collapse else text


def _sections(node: AgentNode, sections: dict[str, str]) -> dict[str, str]:
    by_id = {s.id: s for s in node.prompt_sections}
    collapse = node.kind == "specialist"  # a specialist section sits inside one prompt line
    out: dict[str, str] = {}
    for sid, raw in sections.items():
        section = by_id.get(sid)
        if section is None:  # the key is client text: never echo it
            raise AgentConfigError(f"An unknown section was submitted for {node.label}.")
        if not section.editable:
            raise AgentConfigError(f"Section '{sid}' of {node.label} is not editable.")
        text = _clean(raw, collapse=collapse, what=f"Section '{sid}'")
        if len(text) > section.max_chars:
            raise AgentConfigError(
                f"Section '{sid}' is {len(text)} characters; the limit is {section.max_chars}.")
        default = _clean(section.text, collapse=collapse, what=f"Section '{sid}'")
        if text != default:
            out[sid] = text
    return out


def _extras(node: AgentNode, extras: list[str]) -> list[str]:
    cleaned = [_clean(x, collapse=True, what="An added instruction") for x in extras]
    if len(cleaned) > node.max_extra_instructions:
        raise AgentConfigError(
            f"{node.label} accepts at most {node.max_extra_instructions} added instructions.")
    for x in cleaned:
        if len(x) > node.max_extra_instruction_chars:
            raise AgentConfigError(
                f"An added instruction is {len(x)} characters; the limit is "
                f"{node.max_extra_instruction_chars}.")
    return cleaned


def _max_iters(node: AgentNode, value: int | None) -> int | None:
    if value is None:
        return None
    if node.max_iters_limit is None:
        raise AgentConfigError(f"{node.label} does not accept a max tool iterations setting.")
    if not 1 <= value <= node.max_iters_limit:
        raise AgentConfigError(f"Max tool iterations must be between 1 and {node.max_iters_limit}.")
    return None if value == node.max_iters else value


def _enabled(node: AgentNode, value: bool | None) -> bool | None:
    if value is None:
        return None
    if not node.enabled_editable:
        raise AgentConfigError(f"{node.label} cannot be switched off.")
    return None if value else False  # on is the default, so only "off" is stored


def validate_override(node: AgentNode, override: AgentOverride) -> AgentOverride:
    """``override`` normalised for ``node``, or ``AgentConfigError``. Sparse: a section equal to
    its default, the default model, the default max tool iterations and "on" are dropped as "not
    overridden"; blank text is refused."""
    max_iters = _max_iters(node, override.max_iters)
    enabled = _enabled(node, override.enabled)
    model = override.model
    if model is not None:
        if not node.model_editable:
            raise AgentConfigError(f"The model of {node.label} is not editable.")
        if model not in allowed_models():
            raise AgentConfigError("That model is not in this deployment's allowed set.")
        if model == node.default_model:
            model = None
    prompt = None
    if override.prompt is not None:
        prompt = PromptOverride(sections=_sections(node, override.prompt.sections),
                                extra_instructions=_extras(node, override.prompt.extra_instructions))
        if not (prompt.sections or prompt.extra_instructions):
            prompt = None
    return AgentOverride(model=model, prompt=prompt, max_iters=max_iters, enabled=enabled)


def evaluator_disabled(overrides: dict[str, AgentOverride]) -> bool:
    """True when the saved configuration switched the grounding evaluator off (P83)."""
    override = overrides.get(EVALUATOR)
    return override is not None and override.enabled is False


def stamp(snapshot: Snapshot, overrides: dict[str, AgentOverride],
          result: AgentResult) -> AgentConfigStamp | None:
    """Which saved edits took part in this answer: the orchestrator's (it answers every turn),
    those of the specialists it consulted, and a switched-off evaluator (P83), which marks every
    answer. None when no edit applied."""
    involved = {ORCHESTRATOR, *(a.agent for a in result.agents_consulted)}
    edited = sorted(a for a in involved if a in overrides)
    off = evaluator_disabled(overrides)
    if not edited and not off:
        return None
    return AgentConfigStamp(revision=snapshot.revision, edited_agents=edited,
                            evaluator_disabled=off)


def _kept(node: AgentNode, override: AgentOverride) -> AgentOverride | None:
    try:
        return validate_override(node, override)
    except AgentConfigError:
        return None


def _fit(node: AgentNode, override: AgentOverride) -> AgentOverride:
    """``override`` with whatever ``node`` no longer accepts dropped, field by field (P82)."""
    whole = _kept(node, override)
    if whole is not None:
        return whole
    model = _kept(node, AgentOverride(model=override.model)) if override.model else None
    sections: dict[str, str] = {}
    extras: list[str] = []
    prompt = override.prompt or PromptOverride()
    for sid, text in prompt.sections.items():
        kept = _kept(node, AgentOverride(prompt=PromptOverride(sections={sid: text})))
        sections.update(kept.prompt.sections if kept and kept.prompt else {})
    for text in prompt.extra_instructions[: node.max_extra_instructions]:
        kept = _kept(node, AgentOverride(prompt=PromptOverride(extra_instructions=[text])))
        extras.extend(kept.prompt.extra_instructions if kept and kept.prompt else [])
    max_iters = _kept(node, AgentOverride(max_iters=override.max_iters))
    enabled = _kept(node, AgentOverride(enabled=override.enabled))
    return validate_override(node, AgentOverride(
        model=model.model if model else None,
        prompt=PromptOverride(sections=sections, extra_instructions=extras),
        max_iters=max_iters.max_iters if max_iters else None,
        enabled=enabled.enabled if enabled else None))


def reconcile(nodes: list[AgentNode], document: AgentConfigDocument) -> tuple[AgentConfigDocument, list[str]]:
    """An old revision's configuration fitted to today's agents, for a revert: an agent, section
    or model that no longer exists, or an edit past today's limits, is dropped rather than
    refused. Returns the fitted document and the agents it changed."""
    by_name = {n.name: n for n in nodes}
    agents: dict[str, AgentOverride] = {}
    adjusted: list[str] = []
    for agent, override in document.agents.items():
        node = by_name.get(agent)
        fitted = _fit(node, override) if node is not None else None
        if fitted != override:
            adjusted.append(agent)
        if fitted is not None and not is_empty(fitted):
            agents[agent] = fitted
    return AgentConfigDocument(agents=agents), sorted(adjusted)


def changed_agents(before: AgentConfigDocument, after: AgentConfigDocument) -> list[str]:
    """Agents whose saved edits differ between two configurations."""
    names = before.agents.keys() | after.agents.keys()
    return sorted(n for n in names if before.agents.get(n) != after.agents.get(n))
