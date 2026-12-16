"""The conversational path: the orchestrator answers a turn itself (refactor plan T5.2; P28).

Capability answers are grounded in the **live tool manifest**: the orchestrator's gateway scope is
``{"*"}``, so ``list_tools`` returns every registered tool, including every specialist's.
Awareness never implies invocation — this path calls no tool and states no figure.

There is no module cache (R-34). ``ManifestCache`` is held by the per-process ``AgentRuntime``
(``agents.public``) and keeps a manifest only once it lists tools, so a gateway that was down on the
first conversational turn no longer pins the tool-less manifest until restart (BUG-3).
"""

from __future__ import annotations

from dataclasses import dataclass

from chennai_platform.contracts import AgentResult, AgentStatus
from chennai_platform.observability import get_logger
from chennai_platform.shared.llm import CallOptions, chat_complete

from agents import roster
from agents._runtime import GatewayClient
from agents._runtime.context import RunContext, TurnRequest
from agents.domain.labels import source_label
from agents.orchestrator.prompts import CONVERSATION_RULES, conversation_persona

logger = get_logger("orchestrator")

_CONVERSATION_HISTORY_TURNS = 6    # a conversational reply sees a little more than the router
_FALLBACK_REPLY = (
    "Hi! I'm ChennAI, your Counterparty Credit Risk assistant for Bank of Madras (demo data). I can help "
    "with counterparty exposure and stress, limits and breaches, capital & RWA, market-risk "
    "HVAR/GSST, delivery tickets and releases, and metric definitions or lineage. What would "
    "you like to look at?"
)
_ATLATICA_LINE = (
    "\nI also use the Atlatica retrieval subsystem to enrich answers with metric definitions, "
    "entity resolution, data lineage, data-quality state, and (on request) data-quality "
    "anomalies. All data is fictional demo material for 'Bank of Madras'."
)


def _tool_lines(tools: list[dict]) -> list[str]:
    by_sys: dict[str, list[str]] = {}
    for t in tools:
        # Tool descriptors carry name + source_system (HTTP) — fall back to the namespace prefix.
        src = t.get("source_system") or t.get("domain") or t["name"].split(".")[0]
        headline = (t.get("description") or "").split(". ")[0].strip()
        by_sys.setdefault(src, []).append(f"{t['name']} — {headline}")
    lines = ["\nData tools I have access to, by source system:"]
    for src in sorted(by_sys):
        lines.append(f"  {source_label(src)} ({src}):")
        lines.extend(f"    - {entry}" for entry in by_sys[src])
    return lines


async def _build_manifest(gateway: GatewayClient) -> tuple[str, bool]:
    """``(manifest, listed_tools)``. Degrades to the roster alone when the gateway is unreachable."""
    lines = ["Specialist agents I coordinate (I call them only when a turn needs data):"]
    lines.extend(f"  - {a.name}: {a.purpose}" for a in roster.in_order(roster.PROMPT_ORDER))
    try:
        tools = await gateway.list_tools("orchestrator")
    except Exception:
        tools = []
    if tools:
        lines.extend(_tool_lines(tools))
    lines.append(_ATLATICA_LINE)
    return "\n".join(lines), bool(tools)


async def capability_manifest(gateway: GatewayClient) -> str:
    """A compact capability summary built from whatever the live registry returns, uncached."""
    return (await _build_manifest(gateway))[0]


@dataclass
class ManifestCache:
    """One per process. Stores a manifest only when it listed tools (BUG-3)."""

    value: str | None = None

    async def get(self, gateway: GatewayClient) -> str:
        if self.value is not None:
            return self.value
        manifest, listed_tools = await _build_manifest(gateway)
        if listed_tools:
            self.value = manifest
        return manifest


def _system_prompt(manifest: str, memory_context: str | None, persona: str) -> str:
    # Only the locked rules are formatted: persona text (which a saved edit may supply, P81) never
    # passes through ``.format``, so a brace in it can neither raise nor alter the manifest.
    system = persona + CONVERSATION_RULES.format(manifest=manifest)
    if memory_context:
        system += (
            "\n\nConversation memory (continuity only, never a data source — do not state figures "
            f"from it):\n{memory_context}"
        )
    return system


async def conversational_reply(request: TurnRequest, ctx: RunContext, model: str,
                               manifest: str) -> AgentResult:
    """One friendly orchestrator reply for a conversational turn — no specialists, no provenance."""
    messages: list[dict] = [{"role": "system",
                             "content": _system_prompt(manifest, request.memory_context,
                                                       conversation_persona(
                                                           request.override_for("orchestrator")))}]
    for turn in request.history[-_CONVERSATION_HISTORY_TURNS:]:
        messages.append({"role": turn.role, "content": turn.content})
    messages.append({"role": "user", "content": request.question})
    try:
        reply = await chat_complete(ctx.llm, model=model, messages=messages,
                                    options=CallOptions(temperature=0.3))
        narrative = (reply.content or "").strip()
    except Exception as e:
        logger.info("conversational reply failed: %s", type(e).__name__,
                    extra={"correlation_id": ctx.correlation_id})
        narrative = _FALLBACK_REPLY
    return AgentResult(agent="orchestrator", status=AgentStatus.OK, claims=[], warnings=[],
                       limitations=[], correlation_id=ctx.correlation_id, narrative=narrative)
