"""The agent runtime's synthetic tools — names, descriptors and handlers in one module (T4.4, R-32).

Two tools are synthesized by the runtime rather than fetched through the gateway:
``resolve_counterparty`` (name → canonical id via the registry resolver) and ``calculate`` (exact
arithmetic over the grounded rows, so the model never does mental math — P11). This module also owns
the conversion of gateway tool descriptors into OpenAI function tools.

The names live in the harness, not in ``agents.domain``, because the harness dispatches them and may
not import from the domain layer above it (tests/structure/test_layering.py); ``agents.domain
.tool_names`` re-exports :class:`RuntimeTool` beside the other families. Anything credit-risk
specific — the field names the calculator's description cites — is supplied by the domain.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from chennai_platform.contracts import AgentErrorCode
from chennai_platform.contracts.retrieval import ResolvedEntity
from simpleeval import EvalWithCompoundTypes

from .gateway import ToolDescriptor, ToolInvocation
from .resolver import RegistryResolver


class RuntimeTool(StrEnum):
    RESOLVE = "resolve_counterparty"
    CALCULATE = "calculate"


@dataclass(frozen=True)
class RuntimeToolDef:
    name: str
    descriptor: dict
    handler: Callable[..., Any]


# ---- calculate ---------------------------------------------------------------------------------
_CALC_FUNCS: dict[str, Any] = {
    "mean": statistics.fmean,
    "median": statistics.median,
    "sum": sum,
    "min": min,
    "max": max,
    "len": len,
    "count": len,
    "round": round,
    "abs": abs,
    "sqrt": math.sqrt,
    "stdev": statistics.pstdev,
    "sorted": sorted,
}


def calculate(expression: str, names: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Deterministically evaluate a math/stats expression. Never executes arbitrary code.

    ``names`` exposes the grounded data (e.g. ``rows``) so the model can filter/aggregate over the
    real rows without transcribing them — eliminating both arithmetic and selection errors.
    """
    try:
        evaluator = EvalWithCompoundTypes(functions=_CALC_FUNCS, names=dict(names or {}))
        return {"ok": True, "result": evaluator.eval(expression)}
    except Exception as exc:  # surfaced to the LLM so it can correct the expression
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def calculator_tool(field_hint: str) -> RuntimeToolDef:
    """The calculator; ``field_hint`` names the domain's row fields and gives example expressions."""
    description = (
        "Evaluate an EXACT arithmetic/statistics expression. You MUST use this for ANY "
        "computation — average, sum, median, count, ratio, percentage, min/max, stdev — and "
        "never do the math in your head. The COMPLETE grounded dataset is available here as the "
        "variable `rows` (a list of dicts with the same fields shown in the JSON, "
        + field_hint
        + "Supports + - * / ** %, comparisons, list literals/comprehensions, and functions: "
        "mean, median, sum, min, max, len, count, round, abs, sqrt, stdev, sorted."
    )
    return RuntimeToolDef(
        name=RuntimeTool.CALCULATE,
        descriptor={
            "type": "function",
            "function": {
                "name": RuntimeTool.CALCULATE,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": {"expression": {"type": "string", "description": "Expression to evaluate."}},
                    "required": ["expression"],
                },
            },
        },
        handler=calculate,
    )


def extract_rows(grounded: Mapping[str, Any], list_keys: Sequence[str]) -> list[dict[str, Any]]:
    """Flatten the grounded tool results into the calculator's ``rows`` variable.

    Handles three shapes:
    * a list-bearing response (``list_keys``, in preference order) — the listed rows, each stamped
      with the response's ``as_of_date`` so rows from different dates stay distinguishable;
    * a **flat single-record** response such as ``credit_risk.get_nse`` — the record itself is one
      row;
    * a **list of responses** — one per call when a tool is invoked once per reporting date (P41).
    """
    rows: list[dict[str, Any]] = []

    def _add(value: Any) -> None:
        if not isinstance(value, dict):
            return
        as_of = value.get("as_of_date")
        for key in list_keys:
            listed = value.get(key)
            if isinstance(listed, list) and listed:  # empty list -> fall through to the record
                rows.extend({"as_of_date": as_of, **r} for r in listed if isinstance(r, dict))
                return
        # Flat record: keep the scalar fields (including the envelope's as_of_date).
        scalars = {k: v for k, v in value.items() if not isinstance(v, (dict, list))}
        if scalars:
            rows.append(scalars)

    for value in grounded.values():
        for one in (value if isinstance(value, list) else [value]):
            _add(one)
    return rows


# ---- resolve_counterparty ----------------------------------------------------------------------
@dataclass(frozen=True)
class Resolution:
    payload: dict                       # what the model is shown
    invocation: ToolInvocation          # what the ledger records — successes AND failures (P58)
    entity: ResolvedEntity | None       # alias → canonical entity, for narration


def resolve_counterparty(resolver: RegistryResolver, arguments: Mapping[str, Any]) -> Resolution:
    """Resolve a business name to its canonical counterparty, recording the attempt either way.

    A failed resolution is a REAL failure of the turn (P53): without its record a specialist that
    could not identify the entity looks exactly like one never asked a data question.
    """
    asked = str(arguments.get("name", ""))
    res = resolver.resolve(asked)
    payload: dict[str, Any] = {"status": res.status, "counterparty_id": res.counterparty_id,
                               "candidates": res.candidates}
    if res.counterparty_id:
        payload["display_name"] = resolver.display_name(res.counterparty_id)
        inv = ToolInvocation(tool=RuntimeTool.RESOLVE, ok=True, arguments=dict(arguments))
        entity = ResolvedEntity(counterparty_id=res.counterparty_id, display_name=payload["display_name"])
        return Resolution(payload, inv, entity)
    inv = ToolInvocation(
        tool=RuntimeTool.RESOLVE, ok=False,
        error_code=(AgentErrorCode.ENTITY_AMBIGUOUS if res.status == "ambiguous"
                    else AgentErrorCode.ENTITY_NOT_FOUND),
        error_message=asked, arguments=dict(arguments),
    )
    return Resolution(payload, inv, None)


def resolved_entities_note(resolved: Mapping[str, ResolvedEntity]) -> str:
    """The system-message line naming the entities the orchestrator resolved in code (T7.3, P74)."""
    pairs = "; ".join(f"'{alias}' = {e.counterparty_id} ({e.display_name})" for alias, e in resolved.items())
    return (f"RESOLVED ENTITIES (resolved in code from the question — use these canonical IDs "
            f"directly; call {RuntimeTool.RESOLVE} only for a name not listed here): {pairs}.")


def resolve_tool() -> RuntimeToolDef:
    return RuntimeToolDef(
        name=RuntimeTool.RESOLVE,
        descriptor={
            "type": "function",
            "function": {
                "name": RuntimeTool.RESOLVE,
                "description": (
                    "Resolve a counterparty business name or alias (e.g. 'Goldman', 'Deutsche Bank') to "
                    "its canonical counterparty_id. Use for a counterparty named in words that is not "
                    "already listed under RESOLVED ENTITIES in your instructions. Returns the resolved "
                    "id, or candidates if the name is ambiguous — never guess between them."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {"name": {"type": "string", "description": "Business name or alias."}},
                    "required": ["name"],
                },
            },
        },
        handler=resolve_counterparty,
    )


# ---- gateway descriptors → OpenAI function tools -----------------------------------------------
# OpenAI function names must match ^[a-zA-Z0-9_-]+$ — namespaced tool names contain '.'.
def safe_name(tool: str) -> str:
    return tool.replace(".", "__")


def real_name(safe: str) -> str:
    return safe.replace("__", ".")


# Pydantic stamps these on every field; they are bookkeeping the model doesn't need.
_SCHEMA_NOISE = ("title", "default")


def _clean_property(val: Any) -> dict:
    """Normalise ONE property for the OpenAI tools schema, keeping its constraints.

    Rebuilding each property from an allowlist of ``type`` + ``description`` silently discarded
    every validation constraint on the way to the model — most visibly the 1..200 bound on
    ``limit``. Copy the property instead, and normalise only what an OpenAI function schema
    cannot express: a nullable ``anyOf`` union.
    """
    if not isinstance(val, dict):
        return {"type": "string"}
    entry = {k: v for k, v in val.items() if k not in _SCHEMA_NOISE and k != "anyOf"}
    if "anyOf" in val:
        branches = [b for b in val["anyOf"] if isinstance(b, dict) and b.get("type") != "null"]
        chosen = branches[0] if branches else {"type": "string"}
        # Constraints live INSIDE the chosen branch, not beside it.
        for key, value in chosen.items():
            if key not in _SCHEMA_NOISE:
                entry.setdefault(key, value)
    entry.setdefault("type", "string")
    if isinstance(entry.get("properties"), dict):
        entry["properties"] = {k: _clean_property(v) for k, v in entry["properties"].items()}
    if isinstance(entry.get("items"), dict):
        entry["items"] = _clean_property(entry["items"])
    return entry


def simplify_schema(schema: dict) -> dict:
    """Reduce a Pydantic JSON schema to the object schema OpenAI tools expect."""
    props = schema.get("properties", {})
    out: dict[str, Any] = {
        "type": "object",
        "properties": {key: _clean_property(val) for key, val in props.items()},
        "required": schema.get("required", []),
    }
    if "$defs" in schema:  # carried through so any future $ref stays resolvable
        out["$defs"] = schema["$defs"]
    return out


def to_openai_tools(descriptors: list[ToolDescriptor], names: Sequence[str]) -> list[dict]:
    """The discovered gateway tools named in ``names``, in that order, as OpenAI function tools.

    A name discovery did not return is skipped (the gateway's scope is authoritative).
    """
    by_name = {d["name"]: d for d in descriptors}
    return [
        {"type": "function",
         "function": {"name": safe_name(n), "description": by_name[n]["description"],
                      "parameters": simplify_schema(by_name[n]["input_schema"])}}
        for n in names if n in by_name
    ]
