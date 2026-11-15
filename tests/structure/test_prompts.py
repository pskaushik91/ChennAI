"""Standard 6 — prompts short enough to review in one sitting, and not copies of each other.

Refactor plan T0.4 (R-39, R-40). A prompt is any module- or class-level string assignment whose
name ends in ``SYSTEM``/``SYSTEM_PROMPT``/``PROMPT`` or is ``narration_system``. Its text is the
statically-foldable part of the value (literals and ``+`` of literals); an unfoldable piece such as
a ``"".join(...)`` counts as empty, so the length is a lower bound and never a false positive.

Limits: 1 500 characters per prompt (Phase 8 tightens it to 1 200), and no sentence over 80
characters shared by two prompts.
"""

from __future__ import annotations

import ast
import re

from ._scan import assert_allowlisted, parse, python_sources, rel

MAX_PROMPT_CHARS = 1500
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


def prompt_length_offenders() -> dict[str, str]:
    return {k: f"{len(v)} characters (max {MAX_PROMPT_CHARS})"
            for k, v in prompts().items() if len(v) > MAX_PROMPT_CHARS}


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
    assert sum(k.endswith("::SYSTEM_PROMPT") for k in found) >= 6, sorted(found)
    # The default narration prompt moved out of the harness into the domain persona (T4.4).
    assert "agents/domain/persona.py::NARRATION_SYSTEM" in found, sorted(found)
