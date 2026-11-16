"""The tool-first agent harness shared by all specialists (was ``loop.py``; split in T4.4, R-26).

A live LLM decides which tools to call with which arguments; the harness executes them through the
MCP gateway, records schema-valid results in the grounding guard, the specialist builds structured
claims (thresholds computed in code), and the LLM narrates using ONLY those verified facts. No
live-data claim is ever produced without a tool result.

``run_agent`` reads top to bottom as five steps: build the messages, run the data loop, assemble the
result, write the narrative, return the ``AgentResult``. Everything credit-risk specific arrives on
the ``AgentSpec`` from the domain layer; this module holds none of it.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from chennai_platform.contracts import AgentErrorCode, AgentResult, AgentStatus
from chennai_platform.contracts.retrieval import ResolvedEntity
from chennai_platform.observability import get_logger
from chennai_platform.shared import snapshot_dates_sentence

from .context import RunContext, TurnRequest
from .gateway import ToolInvocation
from .guard import ToolFirstGuard
from .ledger import records_for
from .narration import Grounding, fallback_narrative, narrate
from .results import build_standard_result
from .spec import AgentSpec, BuiltResult
from .tool_loop import LoopSpec, ToolCall, run_tool_loop
from .tools import (
    RuntimeTool,
    real_name,
    resolve_counterparty,
    resolve_tool,
    resolved_entities_note,
    to_openai_tools,
)

logger = get_logger("agent-runtime")

@dataclass
class _Turn:
    """What one run accumulates. Mutable on purpose, and never shared beyond the run."""

    guard: ToolFirstGuard
    invocations: list[ToolInvocation] = field(default_factory=list)
    resolutions: dict[str, ResolvedEntity] = field(default_factory=dict)  # alias the user typed -> entity
    final_text: str = ""
    exhausted: bool = False  # the data loop hit its iteration bound without a final answer


async def run_agent(spec: AgentSpec, request: TurnRequest, ctx: RunContext,
                    guard: ToolFirstGuard | None = None) -> AgentResult:
    # Entities the orchestrator already resolved in code count as this turn's resolutions, so
    # narration knows the alias and the display name are one entity (T7.3). They never touch
    # the guard: a resolution is identity, not grounded data.
    turn = _Turn(guard=guard or ToolFirstGuard(), resolutions=dict(request.resolved_entities))
    model = ctx.model_for(spec.name, request)
    messages = _build_messages(spec, request)
    bound = _max_iters(spec, request)
    turn.final_text = await _run_data_loop(spec, ctx, model, messages, turn, bound)
    built = _cut_short(_assemble(spec, turn), turn, bound)
    narrative = await _narrative_for(spec, request, ctx, model, built, turn)
    return _to_result(spec, ctx, built, narrative, turn)


def _base_prompt(spec: AgentSpec, request: TurnRequest) -> str:
    """The spec's prompt, recomposed from its parts when a saved edit applies (P81). Locked rules
    always come from the spec; an edit can only replace sections and add instructions."""
    override = request.override_for(spec.name)
    prompt = override.prompt if override else None
    if prompt is None or spec.compose is None or not (prompt.sections or prompt.extra_instructions):
        return spec.system_prompt
    return spec.compose({**spec.prompt_sections, **prompt.sections}, prompt.extra_instructions)


def _build_messages(spec: AgentSpec, request: TurnRequest) -> list[dict]:
    # Every specialist is told which reporting dates exist (P41). Without this the model has no
    # way to know a date-stamped tool can be asked for anything but "latest", so trend and
    # comparison questions would silently collapse to a single point.
    system = f"{_base_prompt(spec, request)}\n\nREPORTING DATES: {snapshot_dates_sentence()}"
    if request.resolved_entities:
        system += "\n\n" + resolved_entities_note(request.resolved_entities)
    if request.memory_context:
        system += (
            "\n\nCONVERSATION MEMORY (continuity only — never a substitute for a tool call; still "
            f"fetch live data before stating figures):\n{request.memory_context}"
        )
    return [{"role": "system", "content": system},
            *({"role": t.role, "content": t.content} for t in request.history),
            {"role": "user", "content": request.question}]


def _max_iters(spec: AgentSpec, request: TurnRequest) -> int:
    """The data loop's bound: a saved edit (P83), else the spec's. Narration keeps its own."""
    override = request.override_for(spec.name)
    return (override.max_iters if override else None) or spec.max_iters


async def _run_data_loop(spec: AgentSpec, ctx: RunContext, model: str, messages: list[dict],
                         turn: _Turn, max_iters: int) -> str:
    tools = [resolve_tool().descriptor,
             *to_openai_tools(await ctx.gateway.list_tools(spec.name), spec.gateway_tool_names)]
    outcome = await run_tool_loop(ctx.llm, model=model, messages=messages, spec=LoopSpec(
        tools=tools, dispatch=_data_dispatch(spec, ctx, turn), max_iters=max_iters,
        finalize_on_exhaustion=False))
    turn.exhausted = outcome.exhausted
    return outcome.text


def _data_dispatch(spec: AgentSpec, ctx: RunContext, turn: _Turn) -> Callable[[ToolCall], Awaitable[dict]]:
    async def dispatch(call: ToolCall) -> dict:
        name = real_name(call.name)
        if name == RuntimeTool.RESOLVE:
            res = resolve_counterparty(ctx.resolver, call.arguments)
            turn.invocations.append(res.invocation)
            if res.entity is not None:
                # Remember alias -> canonical entity so narration knows the business name the user
                # typed and the demo display name in the rows are the SAME counterparty.
                turn.resolutions[str(call.arguments.get("name", ""))] = res.entity
            return res.payload
        if name in spec.gateway_tool_names:
            return await _invoke_gateway(spec, ctx, turn, name, call.arguments)
        return {"ok": False, "error_code": AgentErrorCode.UNKNOWN_TOOL,
                "error_message": f"Tool '{name}' not available."}
    return dispatch


async def _invoke_gateway(spec: AgentSpec, ctx: RunContext, turn: _Turn, name: str,
                          arguments: dict) -> dict:
    started = time.monotonic()
    inv = await ctx.gateway.invoke(name, arguments, spec.name, ctx.correlation_id)
    # Stamped here, once, rather than in each transport client (P58).
    inv.arguments = dict(arguments)
    inv.duration_ms = round((time.monotonic() - started) * 1000, 1)
    turn.invocations.append(inv)
    if inv.ok and inv.data is not None:
        data = spec.annotate(inv.data) if spec.annotate is not None else inv.data
        turn.guard.record_success(name, data)
        return {"ok": True, "data": data}
    return {"ok": False, "error_code": inv.error_code, "error_message": inv.error_message}


def _assemble(spec: AgentSpec, turn: _Turn) -> BuiltResult:
    return (spec.result_builder or build_standard_result)(turn.guard, turn.invocations, spec)


def _cut_short(built: BuiltResult, turn: _Turn, bound: int) -> BuiltResult:
    """An exhausted data loop is reported, never absorbed (P83). With nothing grounded it is a
    FAILED limitation — not the OK "no tool was needed" reply a greeting gets; with something
    grounded the answer is PARTIAL, because the lookup may have stopped before it finished."""
    if not turn.exhausted:
        return built
    if not built.claims:
        msg = (f"This specialist reached its limit of {bound} tool rounds before it fetched the "
               "data, so its part of this answer is missing.")
        return BuiltResult(AgentStatus.FAILED, warnings=built.warnings,
                           limitations=[*built.limitations, msg])
    msg = (f"This specialist reached its limit of {bound} tool rounds, so this part of the answer "
           "may be incomplete.")
    return BuiltResult(AgentStatus.PARTIAL, claims=built.claims, warnings=built.warnings,
                       limitations=[*built.limitations, msg])


async def _narrative_for(spec: AgentSpec, request: TurnRequest, ctx: RunContext, model: str,
                         built: BuiltResult, turn: _Turn) -> str | None:
    if built.claims:
        # Grounded answer: the model analyses the COMPLETE grounded data. ``warnings`` go with it —
        # they are the code-computed material findings, so the narrative cannot omit or contradict
        # a classification the code already made (P46).
        grounding = Grounding(data=turn.guard.all_successes(), resolutions=turn.resolutions,
                              warnings=built.warnings)
        try:
            return await narrate(spec, request, ctx, model, grounding, turn.invocations)
        except Exception as e:  # narration is presentation; never fabricate on failure
            logger.info("narration failed: %s", type(e).__name__,
                        extra={"correlation_id": ctx.correlation_id})
            return fallback_narrative(built.claims)
    if built.status == AgentStatus.OK:
        # Conversational reply: no data tool was needed, so no claims and no provenance. Use the
        # model's own words; it is instructed never to state figures without a tool.
        return turn.final_text or spec.capability_message
    # FAILED / REFUSED: the API renders the (friendly) limitation; any wording the model produced
    # is kept as a hint, never presented as grounded data.
    return turn.final_text or None


def _to_result(spec: AgentSpec, ctx: RunContext, built: BuiltResult, narrative: str | None,
               turn: _Turn) -> AgentResult:
    return AgentResult(
        agent=spec.name, status=built.status, claims=built.claims, warnings=built.warnings,
        limitations=built.limitations, correlation_id=ctx.correlation_id, narrative=narrative,
        severity=spec.severity(built.claims) if spec.severity is not None else None,
        # P58: the ledger rides the result, so no specialist signature changes to carry it.
        tool_calls=records_for(spec.name, turn.invocations),
    )


# ---- binding a spec into a specialist module ---------------------------------------------------
Answer = Callable[..., Awaitable[AgentResult]]


def specialist_entry(spec: AgentSpec) -> tuple[Answer, Callable[[], AgentSpec]]:
    """``answer`` and ``build_spec`` for a specialist module: ``answer, build_spec = specialist_entry(SPEC)``.

    One binding instead of six identical one-line functions (T4.6, R-33). ``build_spec`` stays for
    ``gen_artifacts.py`` and the evaluator roster.
    """
    async def answer(request: TurnRequest, ctx: RunContext,
                     guard: ToolFirstGuard | None = None) -> AgentResult:
        return await run_agent(spec, request, ctx, guard)

    def build_spec() -> AgentSpec:
        return spec

    answer.__doc__ = f"Answer one turn as the {spec.name} specialist (the tool-first harness)."
    return answer, build_spec
