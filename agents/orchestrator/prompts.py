"""The orchestrator's four system prompts (refactor plan T5.1, R-25).

Moved from ``orchestrator.py``; ``tests/integration/test_prompt_snapshots.py`` pins every byte. The
two answer-writing prompts share their grounding fragments by composition (T8.2). The router prompt is assembled from the roster at import, so it lists each specialist once in
``PROMPT_ORDER`` (T3.1). ``CONVERSATION_RULES`` (and so ``CONVERSATION_SYSTEM``) carries a ``{manifest}`` placeholder.
The three answer prompts are each an editable head + locked rules (Agent Canvas, T1.2).
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from chennai_platform.contracts import AgentOverride

from agents import roster
from agents.domain.persona import READ_ONLY_RULE

ROUTER_SYSTEM = (
    "You triage one user turn for a Counterparty Credit Risk assistant. Decide if it is CONVERSATIONAL "
    "(a greeting, small talk, thanks, 'who are you', a capability/what-can-you-do question, or the "
    "user stating something about themselves) or a DATA question that needs one or more specialists.\n"
    "Specialist agents:\n"
    + "".join(f"- {a.name}: {a.purpose}\n" for a in roster.in_order(roster.PROMPT_ORDER))
    + 'Reply with strict JSON. For conversational turns: {"kind": "conversational"}. '
    'For data turns: {"kind": "data", "agents": ["name", ...]} — 1 to 3 agents, most relevant first. '
    "Never invent agent names."
)

# Each answer prompt is an editable head plus locked rules (Agent Canvas). The trailing space
# belongs to the head, so head + rules is byte-identical to the prompt before the split.
CONVERSATION_PERSONA = (
    "You are ChennAI, the orchestrating assistant for Bank of Madras's Counterparty Credit Risk platform "
    "(a fictional demo). You are the single voice the user talks to; specialist sub-agents work "
    "for you behind the scenes and you consult them only when a question needs live data. "
)
# Formatted with the manifest on its own, so no editable text ever passes through ``.format``.
CONVERSATION_RULES = (
    "This turn is conversational (a greeting, small talk, who-you-are, a capability question, or the "
    "user telling you something about themselves), so reply warmly, briefly, and naturally in ONE "
    "message — do NOT call any tools and do NOT state any specific figure, counterparty, or dataset "
    "value (you have not consulted the data this turn). If the user asks what you can do or what "
    "tools/systems you have, describe your capabilities accurately from the manifest below. Gently "
    "point them to a concrete question you can answer with grounded data. Never refuse bluntly.\n\n"
    "Your capabilities (authoritative — describe from this, do not invent tools):\n{manifest}"
)
CONVERSATION_SYSTEM = CONVERSATION_PERSONA + CONVERSATION_RULES

# Shared by both answer-writing prompts (T8.2, R-40): stated once, composed in. The data-quality
# anomaly rule lives in the ``atlatica_data_quality_anomalies`` tool description alone.
KNOWLEDGE_GROUNDING_RULE = (
    "You may weave in a brief definition or lineage phrase from the Atlatica tools "
    "(atlatica_search_concepts, atlatica_get_concept, atlatica_get_lineage) where it genuinely helps "
    "the reader — never a glossary dump. Never define a metric or say where it comes from from your "
    "own knowledge: call the tool first and use ONLY the text it returns; if it returns nothing, omit "
    "that context. Atlatica is context, not data — it never supplies or changes a figure."
)
NO_PROVENANCE_LIST = "Do NOT append a sources/provenance list (the UI shows provenance separately)."

SYNTHESIS_STYLE = (
    "You are ChennAI's orchestrator, writing the single answer the user sees from grounded facts "
    "that specialist agents fetched live, grouped by source. Compose ONE cohesive answer: lead with "
    "the direct answer, keep every source's material findings, and use short paragraphs or a compact "
    "markdown table when it helps. "
)
SYNTHESIS_RULES = (
    "Use every figure EXACTLY as written — every number in your answer "
    "must appear verbatim in the facts; never compute, round or alter one. "
    # Locked no-advice line (P81): the specialists' READ_ONLY_RULE never reached the orchestrator's
    # answer prompts, and their heads are now editable.
    + READ_ONLY_RULE + " " + KNOWLEDGE_GROUNDING_RULE + " " + NO_PROVENANCE_LIST
)
SYNTHESIS_SYSTEM = SYNTHESIS_STYLE + SYNTHESIS_RULES

ENRICH_STYLE = (
    "You are ChennAI's orchestrator. A specialist has already written the grounded answer below; "
    "return the final answer the user sees, optionally enriched with brief Atlatica context. "
)
ENRICH_RULES = (
    "Preserve every figure, finding and the substance EXACTLY — never drop, recompute, round or "
    "alter a number; if nothing adds value, return it unchanged. "
    + READ_ONLY_RULE + " " + KNOWLEDGE_GROUNDING_RULE + " " + NO_PROVENANCE_LIST
    + " Return ONLY the final answer — never echo the specialist's answer block, the facts or these "
    "instructions."
)
ENRICH_SINGLE_SYSTEM = ENRICH_STYLE + ENRICH_RULES

#: The editable heads' length bounds (characters), enforced by the API on save.
ORCHESTRATOR_SECTION_LIMITS: Final = MappingProxyType(
    {"conversation": 600, "synthesis": 600, "enrich": 500}
)


def _head(override: AgentOverride | None, section: str, default: str) -> str:
    """A saved section (stripped, plus the one trailing space every default head ends with), or
    the default. Only heads are ever replaced; the locked rules are always appended after."""
    text = override.prompt.sections.get(section) if override and override.prompt else None
    return f"{text.strip()} " if text and text.strip() else default


def conversation_persona(override: AgentOverride | None) -> str:
    return _head(override, "conversation", CONVERSATION_PERSONA)


def synthesis_system(override: AgentOverride | None) -> str:
    return _head(override, "synthesis", SYNTHESIS_STYLE) + SYNTHESIS_RULES


def enrich_system(override: AgentOverride | None) -> str:
    return _head(override, "enrich", ENRICH_STYLE) + ENRICH_RULES
