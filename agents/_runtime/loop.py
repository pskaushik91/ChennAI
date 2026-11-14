"""Tool-first ReAct loop shared by all specialists.

A live LLM decides which tools to call with which arguments; the runtime executes them
through the MCP gateway, records schema-valid results in the grounding guard, then the
specialist builds structured claims (thresholds computed in code) and the LLM narrates
using ONLY those verified facts. No live-data claim is ever produced without a tool result.
"""

from __future__ import annotations

import json
import math
import statistics
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

from chennai_platform.contracts import AgentErrorCode, AgentResult, AgentStatus, Claim
from chennai_platform.observability import get_logger
from chennai_platform.shared import model_call_kwargs, snapshot_dates_sentence
from simpleeval import EvalWithCompoundTypes

from .gateway import GatewayToolClient, ToolInvocation
from .guard import ToolFirstGuard
from .ledger import records_for
from .resolver import RegistryResolver
from .results import material_findings_directive
from .tools import RuntimeTool

logger = get_logger("agent-runtime")

# ---- Generic calculator (exact arithmetic; the LLM never does mental math) -----------------
# One general-purpose tool, not per-query functions: the LLM supplies numbers from the grounded
# data and an expression; we evaluate it deterministically with a safe evaluator (simpleeval).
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
_CALC_ITERS = 6

#: Sent once when a bounded tool loop runs out of iterations, asking for the answer with what it has.
#: Shared with the orchestrator's enrichment loop; T4.3 folds both loops into one.
FINAL_ANSWER_NUDGE = "Now write the final answer for the user."


def _calculate(expression: str, names: dict[str, Any] | None = None) -> dict[str, Any]:
    """Deterministically evaluate a math/stats expression. Never executes arbitrary code.

    ``names`` exposes the grounded data (e.g. ``rows``) so the model can filter/aggregate over
    the real rows without transcribing them — eliminating both arithmetic and selection errors.
    """
    try:
        evaluator = EvalWithCompoundTypes(functions=_CALC_FUNCS, names=names or {})
        result = evaluator.eval(expression)
        return {"ok": True, "result": result}
    except Exception as exc:  # surfaced to the LLM so it can correct the expression
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


# Response keys holding the PRIMARY row collection, in preference order. `products` is
# deliberately excluded: it is a breakdown nested inside a record (e.g. credit_risk.get_nse),
# so the record itself is the row we want, not its parts.
_ROW_LIST_KEYS = ("items", "snapshots", "rows")


def _extract_rows(grounded_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten the grounded tool results into the calculator's `rows` variable.

    Handles three shapes:
    * a list-bearing response (``items``/``snapshots``/``products``) — the listed rows, each
      stamped with the response's ``as_of_date`` so rows from different dates stay distinguishable;
    * a **flat single-record** response such as ``credit_risk.get_nse`` — the record itself is one
      row (previously these produced NO rows at all, so `rows` was empty whenever the answer came
      from a single-record tool);
    * a **list of responses** — one per call when a tool is invoked once per reporting date (P41),
      which the old dict-only walk skipped entirely.
    """
    rows: list[dict[str, Any]] = []

    def _add(value: Any) -> None:
        if not isinstance(value, dict):
            return
        as_of = value.get("as_of_date")
        for key in _ROW_LIST_KEYS:
            listed = value.get(key)
            if isinstance(listed, list) and listed:  # empty list -> fall through to the record
                for r in listed:
                    if isinstance(r, dict):
                        rows.append({"as_of_date": as_of, **r})
                return
        # Flat record: keep the scalar fields (including the envelope's as_of_date).
        scalars = {k: v for k, v in value.items() if not isinstance(v, (dict, list))}
        if scalars:
            rows.append(scalars)

    for value in grounded_data.values():
        for one in (value if isinstance(value, list) else [value]):
            _add(one)
    return rows


_CALCULATOR_TOOL = {
    "type": "function",
    "function": {
        "name": RuntimeTool.CALCULATE,
        "description": (
            "Evaluate an EXACT arithmetic/statistics expression. You MUST use this for ANY "
            "computation — average, sum, median, count, ratio, percentage, min/max, stdev — and "
            "never do the math in your head. The COMPLETE grounded dataset is available here as the "
            "variable `rows` (a list of dicts with the same fields shown in the JSON, e.g. "
            "entity_type, nse_usd, limit_usd, utilization_pct, collateral_usd). PREFER writing "
            "expressions over `rows` so you never transcribe or miscount, e.g.: "
            "mean([r['nse_usd'] for r in rows if r['entity_type']=='BANK']) ; "
            "len([r for r in rows if r['utilization_pct'] > 80]) ; "
            "sorted([r['utilization_pct'] for r in rows], reverse=True)[:5]. "
            "Supports + - * / ** %, comparisons, list literals/comprehensions, and functions: "
            "mean, median, sum, min, max, len, count, round, abs, sqrt, stdev, sorted."
        ),
        "parameters": {
            "type": "object",
            "properties": {"expression": {"type": "string", "description": "Expression to evaluate."}},
            "required": ["expression"],
        },
    },
}

# result_builder(guard, invocations, correlation_id) -> (status, claims, warnings, limitations)
ResultBuilder = Callable[
    [ToolFirstGuard, list[ToolInvocation], str],
    tuple[AgentStatus, list[Claim], list[str], list[str]],
]


@dataclass
class AgentSpec:
    name: str
    system_prompt: str
    gateway_tool_names: list[str]
    result_builder: ResultBuilder
    narration_system: str = (
        "You are a friendly, sharp Counterparty Credit Risk analyst assistant for Bank of Madras (fictional demo). "
        "You are given the COMPLETE grounded dataset that was fetched live from source systems "
        "(JSON below). Answer the user's question by computing whatever the question needs — "
        "rankings (top/bottom N), aggregates (average, median, sum, count), filters, segments "
        "(e.g. banks only), comparisons — DIRECTLY from these exact rows. "
        "Rules: use ONLY numbers present in or arithmetically derived from this data; never invent "
        "or estimate a figure that isn't supported by it. For ANY arithmetic — average, sum, "
        "median, count, ratio, percentage, min/max, ranking, you MUST call the `calculate` tool and "
        "write the expression over its `rows` variable (the full grounded dataset), e.g. "
        "mean([r['nse_usd'] for r in rows if r['entity_type']=='BANK']); never compute or count in "
        "your head and never transcribe rows (that causes errors). "
        "Show monetary values in $B (2 decimals) and utilization as a percentage, and state the "
        "as-of date. When the data spans MORE THAN ONE as-of date, you are answering a trend or "
        "comparison question: state each date's figure, give the change between them (compute it "
        "with `calculate`, in percentage points for utilization), say which direction it moved, "
        "and name every date you used — never blend dates into a single unattributed number. "
        "AUTHORITATIVE utilization bands (use exactly these, and this is what 'warning "
        "band' / 'breach' mean): OK = utilization_pct <= 85; WARNING = utilization_pct > 85 and "
        "<= 100; BREACH = utilization_pct > 100. When "
        "listing multiple counterparties or the user asks for a table, render a markdown table and "
        "include EVERY row you were asked for (don't truncate). You may add brief, genuinely useful "
        "analysis or context on top of the figures. Be natural and concise; lead with the answer."
    )
    # Shown when the model replies conversationally (no data tool was needed) and produced
    # no text of its own — a friendly capability nudge instead of a blunt refusal.
    capability_message: str = (
        "I'm a Counterparty Credit Risk assistant. Ask me a specific question and I'll pull grounded data."
    )
    max_iters: int = 5


_RESOLVE_TOOL = {
    "type": "function",
    "function": {
        "name": RuntimeTool.RESOLVE,
        "description": (
            "Resolve a counterparty business name or alias (e.g. 'Goldman', 'Deutsche Bank') to "
            "its canonical counterparty_id. Call this first when the user names a counterparty by "
            "words rather than an ID. Returns resolved id, or candidates if the name is ambiguous."
        ),
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Business name or alias."}},
            "required": ["name"],
        },
    },
}


# OpenAI function names must match ^[a-zA-Z0-9_-]+$ — namespaced tool names contain '.'.
def _safe_name(tool: str) -> str:
    return tool.replace(".", "__")


def _real_name(safe: str) -> str:
    return safe.replace("__", ".")


async def _openai_tools(gateway: GatewayToolClient, spec: AgentSpec) -> list[dict]:
    descriptors = {d["name"]: d for d in await gateway.list_tools(spec.name)}
    tools: list[dict] = [_RESOLVE_TOOL]
    for name in spec.gateway_tool_names:
        d = descriptors.get(name)
        if not d:
            continue
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": _safe_name(name),
                    "description": d["description"],
                    "parameters": _simplify_schema(d["input_schema"]),
                },
            }
        )
    return tools


# Pydantic stamps these on every field; they are bookkeeping the model doesn't need.
_SCHEMA_NOISE = ("title", "default")


def _clean_property(val: Any) -> dict:
    """Normalise ONE property for the OpenAI tools schema, keeping its constraints.

    Rebuilding each property from an allowlist of ``type`` + ``description`` silently discarded
    every validation constraint on the way to the model — most visibly the 1..200 bound on
    ``limit``, so the model could ask for 5000 and burn a turn on a VALIDATION_ERROR it had no
    way to foresee. Copy the property instead, and normalise only what an OpenAI function schema
    cannot express: a nullable ``anyOf`` union.
    """
    if not isinstance(val, dict):
        return {"type": "string"}
    entry = {k: v for k, v in val.items() if k not in _SCHEMA_NOISE and k != "anyOf"}
    if "anyOf" in val:
        branches = [b for b in val["anyOf"] if isinstance(b, dict) and b.get("type") != "null"]
        chosen = branches[0] if branches else {"type": "string"}
        # Constraints live INSIDE the chosen branch, not beside it: an Optional[int] with bounds
        # renders as {"anyOf": [{"type": "integer", "minimum": 1, ...}, {"type": "null"}]}.
        for key, value in chosen.items():
            if key not in _SCHEMA_NOISE:
                entry.setdefault(key, value)
    entry.setdefault("type", "string")
    # Recurse so nested shapes stay faithful too. No registered tool needs this today, but the
    # flattening bug above was invisible for exactly as long as nothing exercised it.
    if isinstance(entry.get("properties"), dict):
        entry["properties"] = {k: _clean_property(v) for k, v in entry["properties"].items()}
    if isinstance(entry.get("items"), dict):
        entry["items"] = _clean_property(entry["items"])
    return entry


def _simplify_schema(schema: dict) -> dict:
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


def _assistant_msg_to_dict(msg: Any) -> dict:
    out: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
    if getattr(msg, "tool_calls", None):
        out["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.function.name, "arguments": tc.function.arguments},
            }
            for tc in msg.tool_calls
        ]
    return out


async def _execute_tool_call(
    name: str,
    arguments: dict,
    spec: AgentSpec,
    gateway: GatewayToolClient,
    resolver: RegistryResolver,
    guard: ToolFirstGuard,
    invocations: list[ToolInvocation],
    correlation_id: str,
    resolutions: dict[str, dict],
) -> dict:
    if name == RuntimeTool.RESOLVE:
        asked = str(arguments.get("name", ""))
        res = resolver.resolve(asked)
        payload = {"status": res.status, "counterparty_id": res.counterparty_id, "candidates": res.candidates}
        if res.counterparty_id:
            payload["display_name"] = resolver.display_name(res.counterparty_id)
            # A SUCCESSFUL resolution is recorded too (P58). It grounds no claim, so it never
            # reaches `tools_used`, but it is exactly the step a user wants to see: proof the
            # name they typed was matched to a canonical entity before anything was fetched.
            invocations.append(
                ToolInvocation(tool=RuntimeTool.RESOLVE, ok=True, arguments=dict(arguments))
            )
            # Remember alias -> canonical entity so narration knows the business name the user
            # typed and the demo display name in the rows are the SAME counterparty.
            resolutions[asked] = {
                "counterparty_id": res.counterparty_id, "display_name": payload["display_name"],
            }
        else:
            # A resolution that found nothing is a REAL failure of this turn and must be recorded
            # as one. Previously it returned here silently: `invocations` stayed empty, so a
            # specialist that tried to answer a data question and could not identify the entity
            # was indistinguishable from one that was never asked a data question at all, and
            # `build_standard_result` returned OK with no claims AND no limitation. On a
            # cross-domain turn that let the orchestrator present an answer covering this
            # specialist's domain while the specialist had contributed nothing — the user could
            # not tell the system had never looked. Root rule 3 requires the limitation be stated.
            invocations.append(
                ToolInvocation(
                    tool=RuntimeTool.RESOLVE,
                    ok=False,
                    error_code=(AgentErrorCode.ENTITY_AMBIGUOUS if res.status == "ambiguous"
                                else AgentErrorCode.ENTITY_NOT_FOUND),
                    error_message=asked,
                    arguments=dict(arguments),
                )
            )
        return payload

    if name in spec.gateway_tool_names:
        started = time.monotonic()
        inv = await gateway.invoke(name, arguments, spec.name, correlation_id)
        # Stamped here, once, rather than in each transport client (P58).
        inv.arguments = dict(arguments)
        inv.duration_ms = round((time.monotonic() - started) * 1000, 1)
        invocations.append(inv)
        if inv.ok and inv.data is not None:
            guard.record_success(name, inv.data)
            return {"ok": True, "data": inv.data}
        return {"ok": False, "error_code": inv.error_code, "error_message": inv.error_message}

    return {"ok": False, "error_code": AgentErrorCode.UNKNOWN_TOOL, "error_message": f"Tool '{name}' not available."}


async def _narrate(
    llm: Any,
    model: str,
    spec: AgentSpec,
    question: str,
    grounded_data: dict[str, Any],
    memory_context: str | None = None,
    resolutions: dict[str, dict] | None = None,
    warnings: list[str] | None = None,
    invocations: list[ToolInvocation] | None = None,
) -> str:
    """Analyze + present the answer from the COMPLETE grounded tool data (LLM-side analysis).

    Runs a small tool-loop with ONLY the `calculate` tool so aggregates/ratios are computed
    exactly, deterministically — the model supplies the numbers, the runtime does the math.
    """
    mem = f"\n\nConversation memory (for continuity, not a data source):\n{memory_context}" if memory_context else ""
    # Entity resolution already happened in the tool loop. Without this the model can see the
    # business name in the question ("Goldman Sachs") next to the demo display name in the rows
    # ("Golden State Securities (demo)") and wrongly conclude the entity is absent.
    ent = ""
    if resolutions:
        pairs = "; ".join(
            f"'{alias}' IS {r['counterparty_id']} ({r['display_name']})"
            for alias, r in resolutions.items()
        )
        ent = (
            f"\n\nENTITY RESOLUTION (already performed this turn — treat as fact): {pairs}. "
            "The rows below ARE this counterparty's data. Never say the entity is missing from "
            "the dataset, and never ask the user to confirm the mapping — answer directly, using "
            "the display name."
        )
    messages: list[dict] = [
        {"role": "system", "content": spec.narration_system},
        {
            "role": "user",
            "content": (
                f"User question: {question}{ent}{mem}\n\n"
                f"Complete grounded data fetched live from source systems (JSON):\n"
                f"{json.dumps(grounded_data, indent=2, default=str)}"
                f"{material_findings_directive(warnings or [])}"
            ),
        },
    ]
    tools = [_CALCULATOR_TOOL]
    calc_names = {"rows": _extract_rows(grounded_data), "data": grounded_data}
    for _ in range(_CALC_ITERS):
        resp = await llm.chat.completions.create(
            model=model, temperature=0, messages=messages, tools=tools, tool_choice="auto",
            **model_call_kwargs(model),
        )
        msg = resp.choices[0].message
        messages.append(_assistant_msg_to_dict(msg))
        tool_calls = getattr(msg, "tool_calls", None)
        if not tool_calls:
            return (msg.content or "").strip()
        for tc in tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            is_calc = tc.function.name == RuntimeTool.CALCULATE
            result = (
                _calculate(str(args.get("expression", "")), calc_names)
                if is_calc
                else {"ok": False, "error": "unknown tool"}
            )
            if invocations is not None:
                # The aggregate the answer quotes was computed HERE. Recording it (P58) is what
                # lets the audit show the exact expression behind a total the user is reading.
                invocations.append(ToolInvocation(
                    tool=RuntimeTool.CALCULATE if is_calc else tc.function.name,
                    ok=bool(result.get("ok", False)),
                    arguments=dict(args),
                    error_code=None if result.get("ok") else AgentErrorCode.CALC_ERROR,
                ))
            messages.append(
                {"role": "tool", "tool_call_id": tc.id, "name": tc.function.name,
                 "content": json.dumps(result, default=str)}
            )
    # Exhausted calc iterations — ask for the final answer with the computed values in context.
    resp = await llm.chat.completions.create(
        model=model, temperature=0,
        messages=messages + [{"role": "user", "content": FINAL_ANSWER_NUDGE}],
        **model_call_kwargs(model),
    )
    return (resp.choices[0].message.content or "").strip()


async def run_agent(
    spec: AgentSpec,
    question: str,
    history: Optional[list[dict]],
    llm: Any,
    model: str,
    gateway: GatewayToolClient,
    resolver: RegistryResolver,
    correlation_id: str,
    guard: Optional[ToolFirstGuard] = None,
    memory_context: Optional[str] = None,
) -> AgentResult:
    guard = guard or ToolFirstGuard()
    invocations: list[ToolInvocation] = []
    resolutions: dict[str, dict] = {}  # business alias the user typed -> canonical entity
    tools = await _openai_tools(gateway, spec)

    # Every specialist is told which reporting dates exist (P41). Without this the model has no
    # way to know a date-stamped tool can be asked for anything but "latest", so trend and
    # comparison questions would silently collapse to a single point.
    system = f"{spec.system_prompt}\n\nREPORTING DATES: {snapshot_dates_sentence()}"
    if memory_context:
        system += (
            "\n\nCONVERSATION MEMORY (continuity only — never a substitute for a tool call; still "
            f"fetch live data before stating figures):\n{memory_context}"
        )
    messages: list[dict] = [{"role": "system", "content": system}]
    for turn in history or []:
        messages.append({"role": turn.get("role", "user"), "content": turn.get("content", "")})
    messages.append({"role": "user", "content": question})

    final_text = ""
    for _ in range(spec.max_iters):
        resp = await llm.chat.completions.create(
            model=model, temperature=0, messages=messages, tools=tools, tool_choice="auto",
            **model_call_kwargs(model),
        )
        msg = resp.choices[0].message
        messages.append(_assistant_msg_to_dict(msg))
        tool_calls = getattr(msg, "tool_calls", None)
        if not tool_calls:
            final_text = (msg.content or "").strip()
            break
        for tc in tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            real_name = _real_name(tc.function.name)
            result = await _execute_tool_call(
                real_name, args, spec, gateway, resolver, guard, invocations, correlation_id,
                resolutions,
            )
            messages.append(
                {"role": "tool", "tool_call_id": tc.id, "name": tc.function.name, "content": json.dumps(result)}
            )

    status, claims, warnings, limitations = spec.result_builder(guard, invocations, correlation_id)

    if claims:
        # Grounded answer: hand the LLM the COMPLETE grounded tool data and let it compute/analyze
        # (rankings, aggregates, filters). Claims (built in code) carry provenance + drive severity.
        # ``warnings`` go with it: they are the code-computed material findings for this turn, so the
        # narrative cannot omit or contradict a classification the code already made.
        try:
            narrative = await _narrate(
                llm, model, spec, question, guard.all_successes(), memory_context, resolutions,
                warnings, invocations,
            )
        except Exception as e:  # narration is presentation; never fabricate on failure
            logger.info("narration failed: %s", type(e).__name__, extra={"correlation_id": correlation_id})
            narrative = _fallback_narrative(claims)
    elif status == AgentStatus.OK:
        # Conversational reply (greeting / capability / clarification): no data tool was needed,
        # so there are no data claims and no provenance. Use the model's own natural words; it is
        # instructed never to state counterparty-specific figures without a tool.
        narrative = final_text or spec.capability_message
    else:
        # FAILED / REFUSED: the API renders the (friendly) limitation. Keep any natural wording
        # the model produced as a hint, but never present it as grounded data.
        narrative = final_text or None

    return AgentResult(
        agent=spec.name,
        status=status,
        claims=claims,
        warnings=warnings,
        limitations=limitations,
        correlation_id=correlation_id,
        narrative=narrative,
        # P58: the ledger rides the result, so no specialist signature changes to carry it.
        tool_calls=records_for(spec.name, invocations),
    )


def _fallback_narrative(claims: list[Claim]) -> str:
    return "\n".join(f"- {c.text} (source: {c.source_system}, as of {c.as_of_date})" for c in claims)
