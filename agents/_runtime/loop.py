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
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from simpleeval import EvalWithCompoundTypes

from chennai_platform.contracts import AgentResult, AgentStatus, Claim
from chennai_platform.observability import get_logger

from .gateway import GatewayToolClient, ToolInvocation
from .guard import ToolFirstGuard
from .resolver import RegistryResolver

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


def _extract_rows(grounded_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten any list-of-rows in the grounded tool results (for the calculator's `rows`)."""
    rows: list[dict[str, Any]] = []
    for value in grounded_data.values():
        if isinstance(value, dict) and isinstance(value.get("items"), list):
            rows.extend(r for r in value["items"] if isinstance(r, dict))
    return rows


_CALCULATOR_TOOL = {
    "type": "function",
    "function": {
        "name": "calculate",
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
        "as-of date. AUTHORITATIVE utilization bands (use exactly these, and this is what 'warning "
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
        "name": "resolve_counterparty",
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


def _openai_tools(gateway: GatewayToolClient, spec: AgentSpec) -> list[dict]:
    descriptors = {d["name"]: d for d in gateway.list_tools(spec.name)}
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


def _simplify_schema(schema: dict) -> dict:
    """Reduce a Pydantic JSON schema to the object schema OpenAI tools expect."""
    props = schema.get("properties", {})
    required = schema.get("required", [])
    clean_props: dict[str, Any] = {}
    for key, val in props.items():
        entry: dict[str, Any] = {}
        # Collapse anyOf/nullable to a plain type where possible.
        if "type" in val:
            entry["type"] = val["type"]
        elif "anyOf" in val:
            non_null = [a.get("type") for a in val["anyOf"] if a.get("type") != "null"]
            entry["type"] = non_null[0] if non_null else "string"
        else:
            entry["type"] = "string"
        if val.get("description"):
            entry["description"] = val["description"]
        clean_props[key] = entry
    return {"type": "object", "properties": clean_props, "required": required}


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


def _execute_tool_call(
    name: str,
    arguments: dict,
    spec: AgentSpec,
    gateway: GatewayToolClient,
    resolver: RegistryResolver,
    guard: ToolFirstGuard,
    invocations: list[ToolInvocation],
    correlation_id: str,
) -> dict:
    if name == "resolve_counterparty":
        res = resolver.resolve(str(arguments.get("name", "")))
        payload = {"status": res.status, "counterparty_id": res.counterparty_id, "candidates": res.candidates}
        if res.counterparty_id:
            payload["display_name"] = resolver.display_name(res.counterparty_id)
        return payload

    if name in spec.gateway_tool_names:
        inv = gateway.invoke(name, arguments, spec.name, correlation_id)
        invocations.append(inv)
        if inv.ok and inv.data is not None:
            guard.record_success(name, inv.data)
            return {"ok": True, "data": inv.data}
        return {"ok": False, "error_code": inv.error_code, "error_message": inv.error_message}

    return {"ok": False, "error_code": "UNKNOWN_TOOL", "error_message": f"Tool '{name}' not available."}


def _narrate(
    llm: Any,
    model: str,
    spec: AgentSpec,
    question: str,
    grounded_data: dict[str, Any],
    memory_context: str | None = None,
) -> str:
    """Analyze + present the answer from the COMPLETE grounded tool data (LLM-side analysis).

    Runs a small tool-loop with ONLY the `calculate` tool so aggregates/ratios are computed
    exactly, deterministically — the model supplies the numbers, the runtime does the math.
    """
    mem = f"\n\nConversation memory (for continuity, not a data source):\n{memory_context}" if memory_context else ""
    messages: list[dict] = [
        {"role": "system", "content": spec.narration_system},
        {
            "role": "user",
            "content": (
                f"User question: {question}{mem}\n\n"
                f"Complete grounded data fetched live from source systems (JSON):\n"
                f"{json.dumps(grounded_data, indent=2, default=str)}"
            ),
        },
    ]
    tools = [_CALCULATOR_TOOL]
    calc_names = {"rows": _extract_rows(grounded_data), "data": grounded_data}
    for _ in range(_CALC_ITERS):
        resp = llm.chat.completions.create(
            model=model, temperature=0, messages=messages, tools=tools, tool_choice="auto"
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
            result = (
                _calculate(str(args.get("expression", "")), calc_names)
                if tc.function.name == "calculate"
                else {"ok": False, "error": "unknown tool"}
            )
            messages.append(
                {"role": "tool", "tool_call_id": tc.id, "name": tc.function.name,
                 "content": json.dumps(result, default=str)}
            )
    # Exhausted calc iterations — ask for the final answer with the computed values in context.
    resp = llm.chat.completions.create(
        model=model, temperature=0,
        messages=messages + [{"role": "user", "content": "Now write the final answer for the user."}],
    )
    return (resp.choices[0].message.content or "").strip()


def run_agent(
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
    tools = _openai_tools(gateway, spec)

    system = spec.system_prompt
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
        resp = llm.chat.completions.create(
            model=model, temperature=0, messages=messages, tools=tools, tool_choice="auto"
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
            result = _execute_tool_call(
                real_name, args, spec, gateway, resolver, guard, invocations, correlation_id
            )
            messages.append(
                {"role": "tool", "tool_call_id": tc.id, "name": tc.function.name, "content": json.dumps(result)}
            )

    status, claims, warnings, limitations = spec.result_builder(guard, invocations, correlation_id)

    if claims:
        # Grounded answer: hand the LLM the COMPLETE grounded tool data and let it compute/analyze
        # (rankings, aggregates, filters). Claims (built in code) carry provenance + drive severity.
        try:
            narrative = _narrate(
                llm, model, spec, question, guard.all_successes(), memory_context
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
    )


def _fallback_narrative(claims: list[Claim]) -> str:
    return "\n".join(f"- {c.text} (source: {c.source_system}, as of {c.as_of_date})" for c in claims)
