"""What the Agent Canvas shows about each agent: its model, prompt parts, locked rules and tools.

``describe_agents`` reads only code defaults — the specs, the roster, the orchestrator's prompt
parts and the evaluator's audit prompt — plus the gateway's tool descriptions for each specialist's
scope. It never raises because the gateway is down or lists malformed descriptors: the tool names
come from the specs, so only the descriptions go missing. A specialist that fails to import does
raise; the API maps that to an error envelope. Saved edits are the API's to attach; this module knows no store.

The API reaches it only through ``agents.public``.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping, Sequence
from typing import Any

from chennai_platform.contracts import AgentNode, PromptSection, ToolInfo
from chennai_platform.observability import get_logger
from chennai_platform.shared.settings import Settings

from agents import roster
from agents._runtime import AgentSpec
from agents._runtime.spec import MAX_ITERS_LIMIT
from agents._runtime.tools import calculator_tool, resolve_tool
from agents.domain.persona import EXTRA_INSTRUCTION_CHARS, MAX_EXTRA_INSTRUCTIONS, SECTION_LIMITS
from agents.domain.tool_names import tool_source_label
from agents.evaluator import EvaluatorDeps, system_prompt
from agents.load import load_agent_module
from agents.orchestrator import prompts
from agents.orchestrator.knowledge_tools import KNOWLEDGE_TOOLS

logger = get_logger("agents.canvas")

_SPECIALIST_SECTION_LABELS = {"role": "Role", "goal": "Goal", "out_of_scope": "Out of scope"}
_ORCHESTRATOR_PURPOSE = ("Classifies each turn, routes it to the specialists, and writes the one "
                         "grounded answer the user sees.")
_EVALUATOR_PURPOSE = ("Independently audits whether each answer's tool arguments reflect the "
                      "question, on a second provider so no model audits itself.")
_KNOWLEDGE_SOURCE = "Atlatica"
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def _first_sentence(text: str | None) -> str | None:
    text = (text or "").strip()
    return _SENTENCE_END.split(text, maxsplit=1)[0] if text else None


def _function_tool(descriptor: Mapping[str, Any], kind: str, source: str | None) -> ToolInfo:
    fn = descriptor["function"]
    return ToolInfo(name=fn["name"], kind=kind, source_system=source,
                    description=_first_sentence(fn.get("description")))


async def _listed_descriptions(gateway: Any, agent: str) -> dict[str, str]:
    """Tool name -> description from the gateway's listing for ``agent``; empty when it is down."""
    try:
        listed = await gateway.list_tools(agent)
        return {d["name"]: d.get("description", "") for d in listed if d.get("name")}
    except Exception as e:  # noqa: BLE001 — the canvas degrades to names, never errors
        logger.info("canvas: tool listing for %s failed: %s", agent, type(e).__name__)
        return {}


def _specialist_tools(spec: AgentSpec, described: Mapping[str, str]) -> list[ToolInfo]:
    gateway = [ToolInfo(name=name, kind="gateway", source_system=tool_source_label(name),
                        description=_first_sentence(described.get(name)))
               for name in spec.gateway_tool_names]
    runtime = [_function_tool(resolve_tool().descriptor, "runtime", None),
               _function_tool(calculator_tool(spec.calculator_field_hint).descriptor, "runtime", None)]
    return gateway + runtime


def _specialist_node(info: roster.AgentInfo, spec: AgentSpec, described: Mapping[str, str],
                     model: str, settings: Settings) -> AgentNode:
    sections = [PromptSection(id=sid, label=_SPECIALIST_SECTION_LABELS[sid], text=text,
                              editable=True, max_chars=SECTION_LIMITS[sid])
                for sid, text in spec.prompt_sections.items()]
    return AgentNode(name=info.name, label=info.label, kind="specialist", purpose=info.purpose,
                     default_model=model, model_editable=True, prompt_sections=sections,
                     locked_rules=list(spec.locked_rules),
                     max_extra_instructions=MAX_EXTRA_INSTRUCTIONS,
                     max_extra_instruction_chars=EXTRA_INSTRUCTION_CHARS,
                     tools=_specialist_tools(spec, described), keywords=list(info.keywords),
                     max_iters=spec.max_iters, max_iters_limit=MAX_ITERS_LIMIT,
                     enabled_editable=True,
                     timeout_seconds=settings.timeouts.specialist)


def _orchestrator_node(model: str) -> AgentNode:
    limits = prompts.ORCHESTRATOR_SECTION_LIMITS
    heads = (("conversation", "Conversation persona", prompts.CONVERSATION_PERSONA),
             ("synthesis", "Cross-domain answer style", prompts.SYNTHESIS_STYLE),
             ("enrich", "Single-domain answer style", prompts.ENRICH_STYLE))
    sections = [PromptSection(id=sid, label=label, text=text, editable=True, max_chars=limits[sid])
                for sid, label, text in heads]
    sections.append(PromptSection(id="router", label="Router", text=prompts.ROUTER_SYSTEM,
                                  editable=False, max_chars=len(prompts.ROUTER_SYSTEM)))
    rules = [prompts.CONVERSATION_RULES, prompts.SYNTHESIS_RULES, prompts.ENRICH_RULES]
    tools = [_function_tool(d, "knowledge", _KNOWLEDGE_SOURCE) for d in KNOWLEDGE_TOOLS]
    return AgentNode(name=roster.ORCHESTRATOR, label=roster.ORCHESTRATOR_LABEL, kind="orchestrator",
                     purpose=_ORCHESTRATOR_PURPOSE, default_model=model, model_editable=True,
                     prompt_sections=sections, locked_rules=rules, max_extra_instructions=0,
                     tools=tools, keywords=[])


def _evaluator_node(evaluator: EvaluatorDeps | None, settings: Settings) -> AgentNode:
    text = system_prompt()
    section = PromptSection(id="system", label="Audit prompt", text=text, editable=False,
                            max_chars=len(text))
    return AgentNode(name=roster.EVALUATOR, label="Grounding evaluator", kind="evaluator",
                     purpose=_EVALUATOR_PURPOSE if evaluator else "Not configured for this deployment.",
                     default_model=evaluator.model if evaluator else None, model_editable=False,
                     prompt_sections=[section], locked_rules=[], max_extra_instructions=0,
                     tools=[], keywords=[], enabled_editable=evaluator is not None,
                     timeout_seconds=settings.timeouts.evaluator)


async def describe_agents(runtime: Any) -> list[AgentNode]:
    """Orchestrator, the six specialists in ``roster.ROSTER`` order, then the evaluator.

    ``runtime`` is an ``agents.public.AgentRuntime`` (typed loosely: that module imports this one).
    The six tool listings run concurrently, each failing on its own.
    """
    ctx = runtime.ctx_base
    specs: Sequence[AgentSpec] = [load_agent_module(i.name).build_spec() for i in roster.ROSTER]
    described = await asyncio.gather(*(_listed_descriptions(ctx.gateway, s.name) for s in specs))
    specialists = [_specialist_node(info, spec, desc, runtime.model, ctx.settings)
                   for info, spec, desc in zip(roster.ROSTER, specs, described, strict=True)]
    return [_orchestrator_node(runtime.model), *specialists,
            _evaluator_node(runtime.evaluator, ctx.settings)]
