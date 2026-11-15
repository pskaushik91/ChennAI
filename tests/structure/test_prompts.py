"""Standard 6 — prompts short enough to review in one sitting, and not copies of each other.

Refactor plan T0.4 (R-39, R-40). A prompt is any module- or class-level string assignment whose
name ends in ``SYSTEM``/``SYSTEM_PROMPT``/``PROMPT`` or is ``narration_system``. Its text is the
statically-foldable part of the value (literals and ``+`` of literals); an unfoldable piece such as
a ``"".join(...)`` counts as empty, so the length is a lower bound and never a false positive.

Specialist prompts are built by ``agents.domain.persona.compose_prompt`` since T8.1 (P76), so a
static fold sees nothing; they are measured on the composed text instead, from the roster. They
share their persona and rule lines BY CONSTRUCTION — one constant, composed in — so they are exempt
from the shared-sentence check, which hunts copy-pasted text.

Limits: 1 200 characters per prompt (tightened from 1 500 by T8.1), and no sentence over 80
characters shared by two static prompts.
"""

from __future__ import annotations

import ast
import importlib
import re

from agents.roster import ROSTER

from ._scan import assert_allowlisted, parse, python_sources, rel

MAX_PROMPT_CHARS = 1200
MAX_SHARED_SENTENCE = 80
_PROMPT_NAME = re.compile(r"(^|_)(SYSTEM|SYSTEM_PROMPT|PROMPT)$|^narration_system$")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def _fold(node: ast.AST | None) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _fold(node.left) + _fold(node.right)
    return ""


def _assignments(body: list[ast.stmt], prefix: str):
    for node in body:
        if isinstance(node, ast.ClassDef):
            yield from _assignments(node.body, f"{prefix}{node.name}.")
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    yield f"{prefix}{t.id}", t.id, node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            yield f"{prefix}{node.target.id}", node.target.id, node.value


def prompts() -> dict[str, str]:
    """``{"path::NAME": text}`` for every prompt constant in the tree."""
    out: dict[str, str] = {}
    for path in python_sources():
        for qual, name, value in _assignments(parse(path).body, ""):
            if _PROMPT_NAME.search(name):
                text = _fold(value)
                if text:
                    out[f"{rel(path)}::{qual}"] = text
    return out


# Prompts assembled from shared fragments (T8.2), measured on their real text like the specialists'.
# Since the Agent Canvas split (T1.2) each answer prompt is a head + rules concatenation of names.
_COMPOSED_CONSTANTS = (("agents.orchestrator.prompts", "CONVERSATION_SYSTEM"),
                       ("agents.orchestrator.prompts", "SYNTHESIS_SYSTEM"),
                       ("agents.orchestrator.prompts", "ENRICH_SINGLE_SYSTEM"))


def composed_prompts() -> dict[str, str]:
    """``{"path::NAME": text}`` for every prompt built at import rather than written as one literal."""
    out: dict[str, str] = {f"{mod.replace('.', '/')}.py::{name}": getattr(importlib.import_module(mod), name)
                           for mod, name in _COMPOSED_CONSTANTS}
    for info in ROSTER:
        module = importlib.import_module(info.module)
        out[f"{info.module.replace('.', '/')}.py::SYSTEM_PROMPT"] = module.SYSTEM_PROMPT
    return out


def prompt_length_offenders() -> dict[str, str]:
    every = {**prompts(), **composed_prompts()}
    return {k: f"{len(v)} characters (max {MAX_PROMPT_CHARS})"
            for k, v in every.items() if len(v) > MAX_PROMPT_CHARS}


def shared_sentence_offenders() -> dict[str, str]:
    owners: dict[str, set[str]] = {}
    for key, text in prompts().items():
        for s in _SENTENCE_SPLIT.split(text):
            s = s.strip()
            if len(s) > MAX_SHARED_SENTENCE:
                owners.setdefault(s, set()).add(key)
    out: dict[str, str] = {}
    for sentence, keys in owners.items():
        if len(keys) > 1:
            pair = " | ".join(sorted(keys))
            out[pair] = out.get(pair, "") + f"[{sentence[:60]}…] "
    return {k: v.strip() for k, v in out.items()}


def test_prompt_budget() -> None:
    assert_allowlisted("prompt_length", prompt_length_offenders())


def test_no_shared_prompt_sentences() -> None:
    assert_allowlisted("prompt_shared_sentence", shared_sentence_offenders())


def test_prompt_scan_finds_the_prompts() -> None:
    """Every specialist prompt plus the orchestrator's and the evaluator's must be seen."""
    found = prompts()
    specialist = {k: v for k, v in composed_prompts().items() if k.endswith("::SYSTEM_PROMPT")}
    assert len(specialist) == len(ROSTER) == 6
    assert all(v.startswith("You are ChennAI's") for v in specialist.values())
    # The default narration prompt moved out of the harness into the domain persona (T4.4).
    assert "agents/domain/persona.py::NARRATION_SYSTEM" in found, sorted(found)
