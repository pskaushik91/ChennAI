"""What the API remembers about the user from one turn (T6.1, P16): light, durable self-facts.

Fact extraction is an LLM call, so it runs only when the message carries a first-person cue —
ordinary data questions add no latency. It is best-effort: any failure returns no facts, logged by
exception type only, and never blocks the answer. Entity linking is deterministic and lives behind
``agents.public.link_entities``.
"""

from __future__ import annotations

import re
from typing import Any, TypedDict

from chennai_platform.observability import get_logger
from chennai_platform.shared.llm import CallOptions, chat_complete, parse_json_reply
from pydantic import BaseModel

from agents.public import ChatLLM

logger = get_logger("chennai-api")

_FACT_SYSTEM = (
    "Extract only DURABLE facts the user explicitly states about THEMSELVES from their message "
    "(not about counterparties or data). Return strict JSON: "
    '{"user_name": string|null, "interests": string[], "note": string|null}. '
    "interests = topics/metrics they say they care about. If nothing is stated, use null/[]."
)

# First-person cues that indicate the user is stating something about themselves.
_PERSONAL_CUE = re.compile(
    r"\b(my name|i am|i'm|im |call me|i prefer|i like|i care about|i'm interested|i work|"
    r"i want to focus|address me)\b",
    re.IGNORECASE,
)

_MESSAGE_CHARS = 1000      # extraction input bound
_NOTE_KEY_CHARS = 40       # a note's key is its first 40 characters


class Fact(TypedDict):
    """One memory fact, in the shape ``ConversationMemory.add_turn`` stores."""

    key: str
    value: str


class UserFacts(BaseModel):
    """The fact-extraction reply. Fields stay ``Any``: each is type-checked where it is used."""

    user_name: Any = None
    interests: Any = None
    note: Any = None


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _facts_from(data: UserFacts) -> list[Fact]:
    facts: list[Fact] = []
    if name := _text(data.user_name):
        facts.append(Fact(key="user_name", value=name))
    for raw in data.interests or []:
        if interest := _text(raw):
            facts.append(Fact(key=f"interest:{interest.lower()}", value=interest))
    if note := _text(data.note):
        facts.append(Fact(key=f"note:{note[:_NOTE_KEY_CHARS]}", value=note))
    return facts


async def extract_facts(llm: ChatLLM, model: str, message: str) -> list[Fact]:
    """Light LLM fact extraction (hybrid KG). Best-effort; never blocks the answer on failure."""
    if not _PERSONAL_CUE.search(message):
        return []  # no personal cue -> skip the extraction call entirely
    try:
        # NB: this call uses the configured default model and deliberately ignores agent_models --
        # fact extraction is not an agent (P50).
        reply = await chat_complete(llm, model=model, options=CallOptions(json_mode=True), messages=[
            {"role": "system", "content": _FACT_SYSTEM},
            {"role": "user", "content": message[:_MESSAGE_CHARS]},
        ])
    except Exception as e:
        # BUG-12: memory degrades silently otherwise. Type only — a provider error can echo input.
        logger.info("fact extraction failed: %s", type(e).__name__)
        return []
    data = parse_json_reply(reply, UserFacts)
    return [] if data is None else _facts_from(data)
