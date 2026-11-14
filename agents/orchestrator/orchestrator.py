"""Orchestrator: converse OR (classify → resolve entities → route → run specialists → synthesize).

The orchestrator is the **face of ChennAI**: it talks to the user directly for conversational turns
(greetings, small-talk, "who are you", capability questions, personal statements) and only reaches
into specialist sub-agents when a turn actually needs domain data. Specialists do only their domain
part; the orchestrator owns the single user-facing answer.

Design (decisions P14–P16, Phase 3 P28/P29):
- **Conversational ownership:** conversational turns get ONE orchestrator reply (no specialists, no
  provenance). Capability answers are grounded in the **live tool manifest** the orchestrator has
  access to (its gateway scope is `{"*"}` — every registered tool across the six subsystems + lineage,
  including every sub-agent's tools). Awareness ≠ invocation.
- **Deterministic-first routing (P15):** a keyword classifier fast-paths clearly single-domain turns
  to one specialist. Routing is testable without a live model.
- **LLM router (P28):** when the keyword route is empty, an LLM decides conversational-vs-data (and,
  for data, which agents); it also refines multi-domain keyword hits. A model error falls back safely.
- **Progress events (P28):** an injectable callback fires `classifying → resolving_entities →
  agent_running:<name> → synthesizing` for the API's SSE endpoint; absent callback = no-op.
- **Per-agent models (P29):** the request's `agent_models` map (validated at the API) selects the
  model each specialist — and the orchestrator's own classify/synthesis steps — run on.
- **Entity resolution / F2:** ambiguous business aliases (via Atlatica retrieval, falling back to the
  canonical resolver) trigger a clarification response — candidates listed, never auto-picked.
- **Grounded synthesis (P14 spirit):** specialist results carry structured per-claim provenance;
  provenance/severity/as-of/data-quality are always code-derived from the claims. The orchestrator
  composes ONE flowing cross-domain narrative that restates the specialists' already-grounded figures
  verbatim; on any synthesis failure it falls back to a deterministic source-sectioned narrative.
- **F5:** a detected cross-system conflict for the same fact is surfaced side-by-side and flagged.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Callable, Optional

from chennai_platform.contracts import (
    AgentConsulted,
    AgentErrorCode,
    AgentResult,
    AgentStatus,
    Claim,
    DataQuality,
    ToolCallRecord,
)
from chennai_platform.observability import get_logger
from chennai_platform.shared import ANCHOR_AS_OF_DATE, model_call_kwargs
from chennai_platform.shared.settings import load_settings

from agents._runtime import (
    GatewayToolClient,
    RegistryResolver,
    make_gateway_client,
    material_findings_directive,
)
from agents._runtime.loop import FINAL_ANSWER_NUDGE
from agents._runtime.retrieval_client import RetrievalClient
from agents.domain.labels import source_label
from agents.domain.tool_names import GatewayTool, KnowledgeTool
from agents.evaluator import evaluate_grounding, not_applicable_verdict
from agents.load import load_agent_module
from agents.orchestrator import knowledge_tools

logger = get_logger("orchestrator")

# progress(stage, agent, status) — consumed by the API's SSE endpoint (P28/P45). Never raises
# upstream. ``status`` is set only on ``agent_finished``.
ProgressCallback = Callable[[str, Optional[str], Optional[str]], None]

# guard_factory(agent_name) -> ToolFirstGuard. Evaluation-only seam (P52): the guard is already an
# injectable dependency on every specialist's ``answer()`` (shared rule 1), but a fan-out turn built
# its guards internally, so the recorded tool results died with the specialist. Supplying a factory
# lets the eval suite own them and read back exactly which tools grounded which agent. Default None
# is today's behaviour — ``run_agent`` constructs its own.
GuardFactory = Callable[[str], Any]

# Parallel fan-out limits (P45). Env-overridable, same pattern as the gateway/retrieval clients.
#   timeout — a specialist can legitimately make ~12 model round-trips (5 tool-loop iterations +
#     6 narration iterations + a flush), so this is generous; it exists to stop a hung provider
#     stalling the whole turn, and sits below the UI/live-smoke client timeouts so a timeout
#     surfaces as an honest partial answer rather than a client-side hang.
#   concurrency — the LLM router caps at 3 agents, but deterministic keyword routing can match
#     all six; this bounds concurrent provider load without throttling any realistic turn.
# Values come from config/services.toml (+ the same env names) via load_settings() (P66). They stay
# module constants only until T5.5 because tests patch them; T5.5 passes Settings in instead.
SPECIALIST_TIMEOUT_SECONDS = load_settings().timeouts.specialist
MAX_CONCURRENT_SPECIALISTS = load_settings().max_concurrent_specialists

# How much conversation each LLM call sees (R-10): named once here; T4.3 finishes the job.
_ROUTER_HISTORY_TURNS = 4          # the router only needs enough to resolve "it" / "that"
_ROUTER_QUESTION_CHARS = 2000      # router input bound; the full question still reaches specialists
_CONVERSATION_HISTORY_TURNS = 6    # a conversational reply sees a little more

# Domain → specialist agent. Keyword sets are ordered; a turn may match several (cross-domain).
_ROUTES: list[tuple[str, list[str]]] = [
    ("limmon", ["limit", "breach", "sub-limit", "sublimit", "hierarchy", "expiry", "over limit",
             "approving authority", "trading limit"]),
    ("capital-rwa", ["rwa", "risk-weighted", "risk weighted", "capital", "cet1", "cet 1", "tier 1",
                     "tier1", "basel", "capital ratio", "capital adequacy"]),
    ("gsst-hvar", ["hvar", "gsst", "var ", "value-at-risk", "value at risk", "market risk",
                   "stressed p&l", "stressed pnl", "historical peak"]),
    ("release-notes", ["release note", "release notes", "changelog", "what shipped", "what's new",
                       "whats new", "known issue", "in the release", "latest release"]),
    ("jira", ["ticket", "jira", "epic", "sprint", "blocker", "blocking", "blocked", "backlog",
              "story", "assignee"]),
    ("nse-stress", ["nse", "net stress", "exposure", "utilization", "utilisation", "counterparty",
                    "stress scenario", "stressed", "collateral", "within limits", "2008 replay",
                    "rate shock", "300bps", "200bps"]),
]

_ALL_AGENTS = ["nse-stress", "limmon", "jira", "capital-rwa", "gsst-hvar", "release-notes"]

def classify(question: str) -> list[str]:
    """Deterministic keyword routing → ordered list of specialist agents (may be empty)."""
    q = question.lower()
    matched: list[str] = []
    for agent, keywords in _ROUTES:
        if any(kw in q for kw in keywords) and agent not in matched:
            matched.append(agent)
    return matched


# One-line purpose per specialist — the roster the orchestrator is aware of and routes to.
_AGENT_PURPOSE = {
    "nse-stress": "counterparty NSE exposure, utilization vs limits, stress-scenario impacts",
    "limmon": "limit hierarchies, hard/soft limit breaches, expiries, approving authorities",
    "capital-rwa": "RWA by category/movement, capital ratios (CET1/Tier 1), Basel metrics",
    "gsst-hvar": "HVAR (value-at-risk) and GSST stressed P&L aggregates per portfolio",
    "jira": "tickets, epics, sprints, blockers",
    "release-notes": "release contents, changelogs, known issues",
}

_ROUTER_SYSTEM = (
    "You triage one user turn for a Counterparty Credit Risk assistant. Decide if it is CONVERSATIONAL "
    "(a greeting, small talk, thanks, 'who are you', a capability/what-can-you-do question, or the "
    "user stating something about themselves) or a DATA question that needs one or more specialists.\n"
    "Specialist agents:\n"
    + "".join(f"- {name}: {purpose}\n" for name, purpose in _AGENT_PURPOSE.items())
    + 'Reply with strict JSON. For conversational turns: {"kind": "conversational"}. '
    'For data turns: {"kind": "data", "agents": ["name", ...]} — 1 to 3 agents, most relevant first. '
    "Never invent agent names."
)


async def llm_route(question: str, history: Optional[list[dict]], llm: Any, model: str) -> Optional[dict]:
    """LLM triage (P28): conversational vs data (+ which agents). Used only when the deterministic
    keyword route is empty or multi-domain.

    Returns ``{"kind": "conversational"}`` or ``{"kind": "data", "agents": [...]}``; None on any
    model/parse failure so the caller can fall back safely.
    """
    try:
        msgs = [{"role": "system", "content": _ROUTER_SYSTEM}]
        for turn in (history or [])[-_ROUTER_HISTORY_TURNS:]:  # helps "it"/"that" follow-ups
            msgs.append({"role": turn.get("role", "user"), "content": turn.get("content", "")})
        msgs.append({"role": "user", "content": question[:_ROUTER_QUESTION_CHARS]})
        resp = await llm.chat.completions.create(
            model=model, temperature=0, response_format={"type": "json_object"}, messages=msgs,
            **model_call_kwargs(model),
        )
        data = json.loads(resp.choices[0].message.content or "{}")
        if data.get("kind") == "conversational":
            return {"kind": "conversational"}
        agents, seen = [], set()
        for a in data.get("agents", []):
            if a in _ALL_AGENTS and a not in seen:
                agents.append(a)
                seen.add(a)
        if agents:
            return {"kind": "data", "agents": agents[:3]}
        return None
    except Exception:
        return None  # deterministic routing / safe fallback remains


# ---- Conversational path (orchestrator is the face of ChennAI) --------------------------------
_MANIFEST_CACHE: dict[str, str] = {}


async def _capability_manifest(gateway: GatewayToolClient) -> str:
    """Build a compact capability summary from the LIVE tool registry the orchestrator can access.

    The orchestrator's gateway scope is ``{"*"}`` so ``list_tools`` returns every tool across all
    subsystems, including every sub-agent's tools. The count is deliberately not hard-coded here —
    the manifest is built from whatever the live registry returns. Memoized per process; awareness
    never implies invocation. Degrades to a minimal roster if the gateway is unreachable.
    """
    key = "manifest"
    if key in _MANIFEST_CACHE:
        return _MANIFEST_CACHE[key]
    lines: list[str] = ["Specialist agents I coordinate (I call them only when a turn needs data):"]
    for name, purpose in _AGENT_PURPOSE.items():
        lines.append(f"  - {name}: {purpose}")
    try:
        tools = await gateway.list_tools("orchestrator")
    except Exception:
        tools = []
    if tools:
        by_sys: dict[str, list[str]] = {}
        for t in tools:
            # Tool descriptors carry name + source_system (HTTP) — fall back to the namespace prefix.
            src = t.get("source_system") or t.get("domain") or t["name"].split(".")[0]
            headline = (t.get("description") or "").split(". ")[0].strip()
            by_sys.setdefault(src, []).append(f"{t['name']} — {headline}")
        lines.append("\nData tools I have access to, by source system:")
        for src in sorted(by_sys):
            label = source_label(src)
            lines.append(f"  {label} ({src}):")
            for entry in by_sys[src]:
                lines.append(f"    - {entry}")
    lines.append(
        "\nI also use the Atlatica retrieval subsystem to enrich answers with metric definitions, "
        "entity resolution, data lineage, data-quality state, and (on request) data-quality "
        "anomalies. All data is fictional demo material for 'Bank of Madras'."
    )
    manifest = "\n".join(lines)
    _MANIFEST_CACHE[key] = manifest
    return manifest


_CONVERSATION_SYSTEM = (
    "You are ChennAI, the orchestrating assistant for Bank of Madras's Counterparty Credit Risk platform "
    "(a fictional demo). You are the single voice the user talks to; specialist sub-agents work "
    "for you behind the scenes and you consult them only when a question needs live data. "
    "This turn is conversational (a greeting, small talk, who-you-are, a capability question, or the "
    "user telling you something about themselves), so reply warmly, briefly, and naturally in ONE "
    "message — do NOT call any tools and do NOT state any specific figure, counterparty, or dataset "
    "value (you have not consulted the data this turn). If the user asks what you can do or what "
    "tools/systems you have, describe your capabilities accurately from the manifest below. Gently "
    "point them to a concrete question you can answer with grounded data. Never refuse bluntly.\n\n"
    "Your capabilities (authoritative — describe from this, do not invent tools):\n{manifest}"
)


async def _conversational_reply(
    question: str, history: Optional[list[dict]], llm: Any, model: str,
    gateway: GatewayToolClient, memory_context: Optional[str], correlation_id: str,
) -> AgentResult:
    """One friendly orchestrator reply for a conversational turn — no specialists, no provenance."""
    system = _CONVERSATION_SYSTEM.format(manifest=await _capability_manifest(gateway))
    if memory_context:
        system += (
            "\n\nConversation memory (continuity only, never a data source — do not state figures "
            f"from it):\n{memory_context}"
        )
    messages: list[dict] = [{"role": "system", "content": system}]
    for turn in (history or [])[-_CONVERSATION_HISTORY_TURNS:]:
        messages.append({"role": turn.get("role", "user"), "content": turn.get("content", "")})
    messages.append({"role": "user", "content": question})
    try:
        resp = await llm.chat.completions.create(model=model, temperature=0.3, messages=messages,
                                                 **model_call_kwargs(model))
        narrative = (resp.choices[0].message.content or "").strip()
    except Exception as e:
        logger.info("conversational reply failed: %s", type(e).__name__,
                    extra={"correlation_id": correlation_id})
        narrative = (
            "Hi! I'm ChennAI, your Counterparty Credit Risk assistant for Bank of Madras (demo data). I can help "
            "with counterparty exposure and stress, limits and breaches, capital & RWA, market-risk "
            "HVAR/GSST, delivery tickets and releases, and metric definitions or lineage. What would "
            "you like to look at?"
        )
    return AgentResult(agent="orchestrator", status=AgentStatus.OK, claims=[], warnings=[],
                       limitations=[], correlation_id=correlation_id, narrative=narrative)


def _failed_specialist(name: str, exc: BaseException, correlation_id: str) -> AgentResult:
    """Placeholder result for a specialist that timed out or raised (P45).

    Carries ZERO claims, so no provenance is fabricated for the domain we failed to reach — the
    honesty is structural, not prompt-dependent (root rules 3 and 4). Only the exception TYPE is
    ever user-visible; the detail stays in the logs (root secrets/observability rules).
    """
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        msg = (f"The {name} specialist did not respond within "
               f"{int(SPECIALIST_TIMEOUT_SECONDS)}s, so its part of this answer is missing.")
    else:
        msg = (f"The {name} specialist failed ({type(exc).__name__}), so its part of this "
               "answer is missing.")
    return AgentResult(agent=name, status=AgentStatus.FAILED, claims=[], warnings=[],
                       limitations=[msg], correlation_id=correlation_id, narrative=None)


def _clarification(alias: str, candidates: list[dict], correlation_id: str,
                   ledger: Optional[list[ToolCallRecord]] = None) -> AgentResult:
    lines = "\n".join(
        f"- **{c['display_name']}** (`{c['counterparty_id']}`)" for c in candidates
    )
    msg = (
        f"The name **“{alias.title()}”** matches more than one counterparty in our data, so "
        f"I don't want to guess. Which did you mean?\n\n{lines}\n\n"
        "Tell me which one (or use its ID) and I'll pull the figures."
    )
    return AgentResult(agent="orchestrator", status=AgentStatus.OK, claims=[], warnings=[],
                       limitations=[], correlation_id=correlation_id, narrative=msg,
                       tool_calls=list(ledger or []))


# ---- Lineage-context path (Phase 4 WS2/S17) — grounded via the Atlatica retrieval API ---------
_LINEAGE_CUES = ("lineage", "where does", "where do ", "where's", "come from", "comes from",
                 "sourced from", "originate", "which desk", "what desk", "which document",
                 "which documents", "what document", "trace ")


def _is_lineage_context(question: str) -> bool:
    """A provenance/lineage question ('where does the FX rate in NSE reporting come from, and which
    desk/documents cover it') — answered from Atlatica's knowledge graph, not live figures."""
    q = question.lower()
    if "lineage" in q or "which desk" in q or "what desk" in q or "which document" in q \
            or "what document" in q:
        return True
    return ("where" in q or "trace" in q) and any(c in q for c in
                                                  ("come from", "comes from", "sourced", "originate"))


async def _lineage_context_reply(question: str, retrieval: Optional[RetrievalClient],
                           correlation_id: str,
                           out_ledger: Optional[list[ToolCallRecord]] = None) -> Optional[AgentResult]:
    """Answer a lineage-grounded question from the retrieval API (chain + owning desk + document).

    Returns None if this isn't clearly a lineage question or retrieval can't ground it, so the
    caller falls back to normal routing. Every claim is provenance-tagged to Atlatica — no figures.
    """
    if retrieval is None:
        return None
    # Anchor on the concept the question is about; default to NSE (the reported metric).
    ledger: list[ToolCallRecord] = []

    def _rec(tool: str, args: dict, ok: bool) -> None:
        # RETRIEVAL_NO_RESULT, not "empty" or "unavailable": `RetrievalClient._get` returns None
        # for a transport failure AND for any non-200, so the two are indistinguishable here.
        # Claiming either would put a guess in the user-facing audit.
        ledger.append(ToolCallRecord(agent="orchestrator", tool=tool, kind="knowledge",
                                     arguments=args, ok=ok,
                                     error_code=None if ok else AgentErrorCode.RETRIEVAL_NO_RESULT))

    search = await retrieval.search_concepts(question)
    _rec(KnowledgeTool.SEARCH, {"query": question}, bool(search and search.get("items")))
    anchor = "ATTR-NSE"
    if search and search.get("items"):
        attr = next((m for m in search["items"] if m["kind"] == "Attribute"), None)
        if attr:
            anchor = attr["concept_id"]
    lin = await retrieval.lineage(anchor, "upstream")
    _rec(KnowledgeTool.LINEAGE, {"concept_id": anchor, "direction": "upstream"},
         bool(lin and lin.get("edges")))
    if not lin or not lin.get("edges"):
        # These calls really executed. Falling through to normal routing must not erase them, or
        # the ledger under-reports on exactly the turns where a lookup came back with nothing.
        if out_ledger is not None:
            out_ledger.extend(ledger)
        return None

    as_of = lin.get("as_of_date", "")
    dq = DataQuality(lin.get("data_quality", "COMPLETE"))
    # Ordered upstream chain (downstream → upstream), e.g. NSE ← MadRisk ← Netting ← FX Conversion ← FX Rates Feed.
    chain = [lin["edges"][0]["from_node"]] + [e["to_node"] for e in lin["edges"]]
    seen, ordered = set(), []
    for n in chain:
        if n not in seen:
            ordered.append(n)
            seen.add(n)
    claims = [Claim(
        text=("Lineage (from Atlatica) for the reported figure: "
              + " ← ".join(ordered)
              + ". The FX rate is applied at the FX Conversion step and sourced from the FX Rates Feed."),
        value=None, unit=None, source_system="atlatica", tool=KnowledgeTool.LINEAGE,
        as_of_date=as_of, data_quality=dq,
    )]

    # Best-effort: the desk and document Atlatica links to the FX/reporting context. The lexical
    # matcher keys on single terms, so search the anchor term "FX".
    ctx = await retrieval.search_concepts("FX") or {}
    _rec(KnowledgeTool.SEARCH, {"query": "FX"}, bool(ctx.get("items")))
    items = ctx.get("items", [])
    desk = next((m for m in items if m["kind"] == "Desk"), None)
    doc = next((m for m in items if m["kind"] == "Document"
                and any(w in ((m.get("definition") or "").lower())
                        for w in ("nse", "refresh", "runbook", "reporting"))),
               next((m for m in items if m["kind"] == "Document"), None))
    if desk:
        claims.append(Claim(
            text=f"Owning desk (Atlatica): {desk['name']} [{desk['concept_id']}].",
            value=None, unit=None, source_system="atlatica", tool=KnowledgeTool.SEARCH,
            as_of_date=as_of, data_quality=dq))
    if doc:
        claims.append(Claim(
            text=f"Related document (Atlatica): {doc['name']} [{doc['concept_id']}].",
            value=None, unit=None, source_system="atlatica", tool=KnowledgeTool.SEARCH,
            as_of_date=as_of, data_quality=dq))

    narrative = (
        "Here's the grounded lineage from Atlatica:\n\n"
        + "\n".join(f"- {c.text}" for c in claims)
        + "\n\nThese are definitions and lineage from the knowledge graph — for live figures, ask me "
        "for the NSE, FX rate, or RWA directly."
    )
    return AgentResult(agent="orchestrator", status=AgentStatus.OK, claims=claims, warnings=[],
                       limitations=[], correlation_id=correlation_id, narrative=narrative,
                       tool_calls=ledger)


async def _detect_ambiguous(question: str, resolver: RegistryResolver,
                      retrieval: Optional[RetrievalClient],
                      out_ledger: Optional[list[ToolCallRecord]] = None,
                      ) -> Optional[tuple[str, list[dict]]]:
    hits = resolver.find_ambiguous(question)
    if not hits:
        return None
    alias, candidates = hits[0]
    # Prefer confirming through Atlatica retrieval (layering rule 2); fall back to the resolver.
    if retrieval is not None:
        res = await retrieval.resolve_entity(alias)
        # A real call against a real service (P58). A clarification turn produces no claims, so
        # without this the audit would show an empty ledger for a turn that genuinely looked.
        if out_ledger is not None:
            out_ledger.append(ToolCallRecord(
                agent="orchestrator", tool=KnowledgeTool.RESOLVE_ENTITY, kind="knowledge",
                arguments={"alias": alias}, ok=res is not None,
                error_code=None if res is not None else AgentErrorCode.RETRIEVAL_NO_RESULT))
        if res and res.get("status") == "AMBIGUOUS":
            candidates = [{"counterparty_id": c["counterparty_id"], "display_name": c["display_name"]}
                          for c in res.get("candidates", [])] or candidates
        elif res and res.get("status") == "RESOLVED":
            return None  # retrieval disambiguated it
    return alias, candidates


def _detect_conflicts(results: list[AgentResult]) -> list[str]:
    """F5: same counterparty 'current exposure' differing across madrisk NSE vs LimMon utilized."""
    nse_by_cp: dict[str, float] = {}
    limmon_by_cp: dict[str, float] = {}
    for r in results:
        for c in r.claims:
            if c.tool == GatewayTool.NSE and c.unit == "USD" and "NSE is" in c.text and c.value:
                m = re.search(r"^(.*?) NSE is", c.text)
                if m:
                    nse_by_cp[m.group(1)] = c.value
            if c.tool == GatewayTool.LIMIT_STATUS and "[ENTITY]" in c.text and c.value is not None:
                # entity utilized is embedded; recover from the label (display name before ' —').
                m = re.search(r"^(.*?) — Entity limit", c.text)
                if m and "utilized" in c.text:
                    um = re.search(r"utilized \$([\d.]+)B", c.text)
                    if um:
                        limmon_by_cp[m.group(1)] = float(um.group(1)) * 1e9
    conflicts: list[str] = []
    for name, nse in nse_by_cp.items():
        for lname, util in limmon_by_cp.items():
            if _same_entity(name, lname) and abs(nse - util) > max(nse, util) * 0.02:
                conflicts.append(
                    f"Cross-system conflict for {name}: MadRisk Credit reports current exposure "
                    f"${nse/1e9:.2f}B while LimMon reports utilized ${util/1e9:.2f}B for the same entity. "
                    f"Both are shown with their sources; the figures do not reconcile."
                )
    return conflicts


def _same_entity(a: str, b: str) -> bool:
    return a.split(" (")[0].strip().lower() in b.lower() or b.split(" (")[0].strip().lower() in a.lower()


def _sectioned_narrative(results: list[AgentResult], agents: list[str]) -> Optional[str]:
    """Deterministic source-sectioned narrative — the synthesis fallback (no LLM, no re-typing)."""
    sections: list[str] = []
    for agent, r in zip(agents, results, strict=True):
        if r.narrative and r.claims:
            src = sorted({source_label(c.source_system) for c in r.claims})
            header = f"**{' + '.join(src)}**" if src else f"**{agent}**"
            sections.append(f"{header}\n\n{r.narrative.strip()}")
        elif r.narrative:
            sections.append(r.narrative.strip())
    return "\n\n---\n\n".join(sections) if sections else None


_SYNTHESIS_SYSTEM = (
    "You are ChennAI's orchestrator, writing the single answer the user sees. Below are grounded "
    "facts that specialist agents fetched live from source systems, grouped by source. Compose ONE "
    "cohesive, flowing answer to the user's question from these facts. "
    "STRICT RULE: use every figure EXACTLY as written — never invent, compute, round, or alter a "
    "number, and every number in your answer must appear verbatim in the facts below. Do not drop a "
    "source's material findings. Lead with the direct answer, be concise and readable (use short "
    "paragraphs or a compact markdown table when it helps), and do NOT append a sources/provenance "
    "list (the UI shows provenance separately).\n"
    "ENRICHMENT: you also have Atlatica knowledge tools (atlatica_search_concepts, "
    "atlatica_get_concept, atlatica_get_lineage). When it genuinely helps the reader understand a "
    "figure, weave in a brief definition or where the figure comes from (lineage) — naturally, in a "
    "phrase or short sentence, not a glossary dump. GROUNDING RULE: you must NOT define, explain, or "
    "describe where a metric comes from using your own knowledge. If you want to add what a metric "
    "MEANS or its lineage, you MUST first call the relevant Atlatica tool and use ONLY the text it "
    "returns; if the tool returns nothing, omit that context rather than guessing. Atlatica is "
    "context, not data — it never changes or supplies a figure. When (and only when) the user "
    "explicitly asks about data quality, anomalies, completeness, staleness, or freshness, call "
    "atlatica_data_quality_anomalies and FAITHFULLY list the specific flags it returns (each flag's "
    "concept/metric + flag type + detail) — these are the grounded metadata anomalies in the "
    "knowledge graph; never claim there are none, and never dismiss them as irrelevant, when the tool "
    "returned flags. Only say none are flagged if the tool returns an empty list. Do not confuse a "
    "record's own data_quality field with this graph-wide anomaly scan. Do not call it otherwise."
)

_ENRICH_ITERS = 4


def _assistant_msg_to_dict(msg: Any) -> dict:
    """Normalize an OpenAI assistant message (with any tool calls) back into a messages-list dict."""
    out: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
    if getattr(msg, "tool_calls", None):
        out["tool_calls"] = [
            {"id": tc.id, "type": "function",
             "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
            for tc in msg.tool_calls
        ]
    return out


async def _run_enrichment_loop(
    llm: Any, model: str, messages: list[dict], retrieval: Optional[RetrievalClient],
    as_of_fallback: str, ledger: Optional[list[ToolCallRecord]] = None,
) -> tuple[Optional[str], list[Claim]]:
    """Bounded tool-loop (mirrors the calculator sub-loop in _runtime/loop.py). Offers the Atlatica
    knowledge tools only when ``retrieval`` is present — so with retrieval absent this is exactly a
    single completion (no behaviour change). Returns ``(text, provenance_claims)``; text is None on
    any model/parse failure so the caller uses its deterministic fallback.
    """
    tools = knowledge_tools.KNOWLEDGE_TOOLS if retrieval is not None else None
    prov: list[Claim] = []
    try:
        for _ in range(_ENRICH_ITERS):
            kwargs: dict = {"model": model, "temperature": 0, "messages": messages,
                            **model_call_kwargs(model)}
            if tools:
                kwargs.update(tools=tools, tool_choice="auto")
            resp = await llm.chat.completions.create(**kwargs)
            msg = resp.choices[0].message
            tool_calls = getattr(msg, "tool_calls", None)
            if not tool_calls:
                return (msg.content or "").strip() or None, prov
            messages.append(_assistant_msg_to_dict(msg))
            for tc in tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = await knowledge_tools.dispatch(tc.function.name, args, retrieval)
                if ledger is not None:
                    # Atlatica context can end up quoted in the answer, so the call that produced
                    # it belongs in the audit even though it never supplies a figure (P58).
                    # A name outside KNOWLEDGE_TOOLS is recorded AS ITSELF: defaulting it to
                    # "atlatica.search" would name a tool that was never called, which is the one
                    # thing the ledger must never do.
                    known = tc.function.name in knowledge_tools.PROVENANCE_TOOL
                    ledger.append(ToolCallRecord(
                        agent="orchestrator",
                        tool=(knowledge_tools.PROVENANCE_TOOL[tc.function.name] if known
                              else tc.function.name),
                        kind="knowledge",
                        arguments=dict(args),
                        ok=bool(result.get("available")),
                        error_code=(None if result.get("available")
                                    else (AgentErrorCode.RETRIEVAL_NO_RESULT if known else AgentErrorCode.UNKNOWN_TOOL)),
                    ))
                if result.get("available"):
                    claim = _atlatica_claim(tc.function.name, result, as_of_fallback)
                    if claim is not None:
                        prov.append(claim)
                messages.append({
                    "role": "tool", "tool_call_id": tc.id, "name": tc.function.name,
                    "content": json.dumps(result, default=str),
                })
        # Exhausted enrichment iterations — ask once for the final answer, no more tools.
        resp = await llm.chat.completions.create(
            model=model, temperature=0,
            messages=messages + [{"role": "user", "content": FINAL_ANSWER_NUDGE}],
            **model_call_kwargs(model),
        )
        return (resp.choices[0].message.content or "").strip() or None, prov
    except Exception:
        return None, prov


async def _synthesize(
    llm: Any, model: str, question: str, results: list[AgentResult],
    retrieval: Optional[RetrievalClient] = None,
    ledger: Optional[list[ToolCallRecord]] = None,
) -> tuple[Optional[str], list[Claim]]:
    """Cross-domain: one flowing narrative restating the specialists' grounded claim texts, optionally
    enriched with Atlatica definitions/lineage/data-quality via LLM knowledge tools.

    Returns ``(narrative, provenance_claims)``. ``narrative`` is None on any model/parse failure so
    the caller falls back to the sectioned narrative. Figures come only from the specialist claim
    texts (which embed exactly-formatted values), so the model presents rather than recomputes;
    provenance/severity stay code-derived upstream.
    """
    grouped: dict[str, list[str]] = {}
    for r in results:
        for c in r.claims:
            label = source_label(c.source_system)
            grouped.setdefault(label, []).append(c.text)
    if not grouped:
        return None, []
    fact_block = "\n\n".join(
        f"From {label}:\n" + "\n".join(f"- {t}" for t in texts) for label, texts in grouped.items()
    )
    # Specialists compute material findings (e.g. a HARD BREACH row) in code. Passing only claim texts
    # dropped them here, so a cross-domain answer could narrate a clean status from one row of a
    # hierarchy while the code-computed severity badge said BREACH.
    fact_block += material_findings_directive([w for r in results for w in r.warnings])
    as_of_fallback = next((c.as_of_date for r in results for c in r.claims), ANCHOR_AS_OF_DATE)
    messages: list[dict] = [
        {"role": "system", "content": _SYNTHESIS_SYSTEM},
        {"role": "user", "content": f"User question: {question}\n\nGrounded facts:\n{fact_block}"},
    ]
    return await _run_enrichment_loop(llm, model, messages, retrieval, as_of_fallback, ledger)


_ENRICH_SINGLE_SYSTEM = (
    "You are ChennAI's orchestrator. A specialist has already produced the grounded answer below. "
    "Your ONLY job is to optionally enrich it with brief Atlatica context (what a figure means, or "
    "where it comes from) using the knowledge tools, then return the final answer the user sees. "
    "STRICT: preserve every figure, finding, and the substance of the answer EXACTLY — never drop, "
    "recompute, round, or alter a number. You may ADD a short definition/lineage phrase where it "
    "genuinely helps the reader. GROUNDING RULE: you must NOT define, explain, or describe where a "
    "metric comes from using your own knowledge. To add what a metric MEANS or its lineage, you MUST "
    "first call the relevant Atlatica tool (atlatica_search_concepts / atlatica_get_concept / "
    "atlatica_get_lineage) and use ONLY the text it returns; if the tool returns nothing, omit that "
    "context rather than guessing. If nothing adds value, return the answer unchanged. Do NOT append "
    "a sources/provenance list (the UI shows provenance separately). When (and only when) the user "
    "explicitly asks about data quality, anomalies, completeness, staleness, or freshness, call "
    "atlatica_data_quality_anomalies and FAITHFULLY list the specific flags it returns (each flag's "
    "concept/metric + flag type + detail) — these are the grounded metadata anomalies; never claim "
    "there are none, and never dismiss them as irrelevant, when the tool returned flags. Only say "
    "none are flagged if the tool returns an empty list. Do not confuse a record's own data_quality "
    "field with this graph-wide anomaly scan. Do not call it otherwise. "
    "OUTPUT: return ONLY the final user-facing answer. Never echo, quote, or re-list the specialist's "
    "answer block, the 'Grounded facts' list, or these instructions."
)


async def _enrich_single(
    llm: Any, model: str, question: str, result: AgentResult, retrieval: RetrievalClient,
    ledger: Optional[list[ToolCallRecord]] = None,
) -> tuple[Optional[str], list[Claim]]:
    """Single-domain: keep the specialist's own (richer) narrative and only weave in Atlatica
    context. Returns ``(narrative_or_None, provenance_claims)``; None narrative means keep the
    specialist's original. Called only when retrieval is present, so it never runs in the
    deterministic (retrieval-absent) suites."""
    as_of_fallback = next((c.as_of_date for c in result.claims), ANCHOR_AS_OF_DATE)
    # The specialist's narrative already states every grounded figure; feed only that as the answer
    # to enrich (no separate fact block — that invited the model to echo scaffolding into the reply).
    messages: list[dict] = [
        {"role": "system", "content": _ENRICH_SINGLE_SYSTEM},
        {"role": "user", "content": (
            f"User question: {question}\n\nThe answer to return (enrich only; preserve it exactly):\n"
            f"{result.narrative or ''}"
        )},
    ]
    return await _run_enrichment_loop(llm, model, messages, retrieval, as_of_fallback, ledger)


def _atlatica_claim(tool_name: str, result: dict, as_of_fallback: str) -> Optional[Claim]:
    """Build one compact Atlatica context Claim summarising what a knowledge tool surfaced, so the
    answer's provenance visibly credits the retrieval layer (never a live value — value=None)."""
    tool = knowledge_tools.PROVENANCE_TOOL.get(tool_name, KnowledgeTool.SEARCH)
    as_of = result.get("as_of_date") or as_of_fallback
    if tool_name == "atlatica_search_concepts":
        names = ", ".join(i.get("name", "") for i in result.get("items", []) if i.get("name"))
        if not names:
            return None
        text = f"Definitions/meaning from Atlatica for: {names}."
    elif tool_name == "atlatica_get_concept":
        name = result.get("name")
        if not name:
            return None
        parts = [f"Concept detail from Atlatica: {name}"]
        if result.get("owner"):
            parts.append(f"owner {result['owner']}")
        if result.get("data_quality"):
            parts.append(f"data-quality {result['data_quality']}")
        text = ", ".join(parts) + "."
    elif tool_name == "atlatica_get_lineage":
        edges = result.get("edges", [])
        if not edges:
            return None
        text = (f"Lineage from Atlatica for {result.get('concept_id', 'the metric')} "
                f"({result.get('direction', 'upstream')}, {len(edges)} hop(s)).")
    elif tool_name == "atlatica_data_quality_anomalies":
        flags = result.get("items", [])
        text = (f"Data-quality anomaly scan from Atlatica: "
                f"{result.get('total', len(flags))} flag(s)"
                + (": " + ", ".join(f"{f.get('name')} [{f.get('flag')}]" for f in flags) if flags else "")
                + ".")
    else:
        return None
    return Claim(text=text, value=None, unit=None, source_system="atlatica", tool=tool,
                 as_of_date=as_of, data_quality=DataQuality.COMPLETE)


async def _merge(results: list[AgentResult], question: str, correlation_id: str,
           agents: list[str], llm: Any, model: str,
           retrieval: Optional[RetrievalClient] = None) -> AgentResult:
    claims = [c for r in results for c in r.claims]
    warnings = [w for r in results for w in r.warnings]
    limitations = [lim for r in results for lim in r.limitations]
    # P58. Claims are flattened here and every result is relabelled "orchestrator", so agent
    # attribution would be lost for good. The ledger keeps it: each record already carries the
    # specialist that made the call, and `gather` preserved input order, so concatenating in
    # `results` order is deterministic. `agents_consulted` is recorded SEPARATELY because a
    # REFUSED or timed-out specialist makes no tool call and would vanish from a derived list.
    ledger: list[ToolCallRecord] = [tc for r in results for tc in r.tool_calls]
    consulted = [AgentConsulted(agent=n, status=r.status) for n, r in zip(agents, results, strict=True)]

    conflicts = _detect_conflicts(results)
    warnings.extend(conflicts)

    # Orchestrator-owned synthesis: one flowing narrative from the grounded claims (P28/user intent),
    # optionally enriched with Atlatica definitions/lineage/data-quality via LLM knowledge tools.
    # Only when there are grounded claims; otherwise (or on failure) use the deterministic sections.
    narrative: Optional[str] = None
    atlatica_claims: list[Claim] = []
    if claims:
        narrative, atlatica_claims = await _synthesize(llm, model, question, results, retrieval,
                                                       ledger)
    if narrative is None:
        narrative = _sectioned_narrative(results, agents)
        atlatica_claims = []  # fell back to the deterministic narrative; no enrichment was used
    if conflicts:
        # F5 stays code-enforced: the flagged discrepancy is appended regardless of the prose.
        narrative = (narrative or "") + "\n\n> ⚠️ " + " ".join(conflicts)

    # P45: a specialist that timed out or failed contributes no claims but DOES contribute a
    # limitation. If some domains answered and others didn't, the turn is honestly PARTIAL —
    # grounded for what we reached, explicit about what we didn't.
    if not claims:
        status = (AgentStatus.FAILED if all(r.status == AgentStatus.FAILED for r in results)
                  else AgentStatus.OK)
    elif any(r.status == AgentStatus.FAILED for r in results):
        status = AgentStatus.PARTIAL
    else:
        status = AgentStatus.OK
    # Atlatica context claims are appended so the answer's provenance visibly credits the knowledge
    # layer (they carry value=None — meaning/structure, never a live figure).
    return AgentResult(agent="orchestrator", status=status, claims=claims + atlatica_claims,
                       warnings=warnings, limitations=limitations, correlation_id=correlation_id,
                       narrative=narrative, tool_calls=ledger, agents_consulted=consulted)


async def run_orchestrator(
    question: str,
    history: Optional[list[dict]],
    llm: Any,
    model: str,
    correlation_id: str,
    gateway: Optional[GatewayToolClient] = None,
    resolver: Optional[RegistryResolver] = None,
    retrieval: Optional[RetrievalClient] = None,
    memory_context: Optional[str] = None,
    agent_models: Optional[dict[str, str]] = None,
    progress: Optional[ProgressCallback] = None,
    guard_factory: Optional[GuardFactory] = None,
    evaluator_llm: Any = None,
    evaluator_model: Optional[str] = None,
    evaluator_roster: Optional[dict] = None,
    evaluator_reasoning_effort: Optional[str] = None,
) -> AgentResult:
    """Run one turn, then attach the independent grounding verdict (P58).

    A thin wrapper on purpose: ``_orchestrate`` has five distinct return points (conversational,
    lineage, clarification, single-domain, cross-domain merge), and evaluating in one place after
    it is the only way to be sure none is missed.
    """
    result = await _orchestrate(
        question, history, llm, model, correlation_id, gateway, resolver, retrieval,
        memory_context, agent_models, progress, guard_factory,
    )

    # Unconfigured -> `evaluation` stays null on EVERY turn, so switching the feature off is
    # uniform rather than leaving conversational turns with a stray NOT_APPLICABLE.
    if evaluator_llm is None or not evaluator_model:
        return result

    # Nothing to ground -> nothing to evaluate. Note this is `not claims and not tool_calls`, NOT
    # "the route was conversational": a FAILED data turn has no claims but DOES have tool calls,
    # and that is precisely the turn worth evaluating — did the system try, did the tool fail, is
    # the limitation honest?
    if not result.claims and not result.tool_calls:
        result.evaluation = not_applicable_verdict(result)
        return result

    if progress is not None:
        try:
            progress("evaluating", None, None)
        except Exception:
            pass
    result.evaluation = await evaluate_grounding(
        question=question, result=result, llm=evaluator_llm, model=evaluator_model,
        roster=evaluator_roster, history=history, memory_context=memory_context,
        correlation_id=correlation_id, reasoning_effort=evaluator_reasoning_effort,
    )
    return result


async def _orchestrate(
    question: str,
    history: Optional[list[dict]],
    llm: Any,
    model: str,
    correlation_id: str,
    gateway: Optional[GatewayToolClient] = None,
    resolver: Optional[RegistryResolver] = None,
    retrieval: Optional[RetrievalClient] = None,
    memory_context: Optional[str] = None,
    agent_models: Optional[dict[str, str]] = None,
    progress: Optional[ProgressCallback] = None,
    guard_factory: Optional[GuardFactory] = None,
) -> AgentResult:
    gateway = gateway or make_gateway_client()
    resolver = resolver or RegistryResolver()
    agent_models = agent_models or {}

    def _emit(stage: str, agent: Optional[str] = None, status: Optional[str] = None) -> None:
        if progress is not None:
            try:
                progress(stage, agent, status)
            except Exception:  # progress is telemetry; never break the answer
                pass

    def _model_for(name: str) -> str:
        return agent_models.get(name, model)

    orch_model = _model_for("orchestrator")

    # 1. Routing. Deterministic keyword match fast-paths clear data turns (P15). When it finds
    #    nothing, an LLM decides conversational-vs-data (P28) — a greeting NEVER fans out to
    #    specialists; the orchestrator answers it itself. Multi-domain keyword hits are optionally
    #    refined by the same LLM router.
    _emit("classifying")
    agents = classify(question)
    if not agents:
        route = await llm_route(question, history, llm, orch_model)
        if route is None or route["kind"] == "conversational" or not route.get("agents"):
            logger.info("route=conversational", extra={"correlation_id": correlation_id})
            return await _conversational_reply(
                question, history, llm, orch_model, gateway, memory_context, correlation_id
            )
        agents = route["agents"]
    elif len(agents) > 1:
        refined = await llm_route(question, history, llm, orch_model)
        if refined and refined["kind"] == "data" and refined.get("agents"):
            logger.info("route llm=%s (deterministic=%s)", ",".join(refined["agents"]),
                        ",".join(agents), extra={"correlation_id": correlation_id})
            agents = refined["agents"]

    # 1b. Lineage-grounded question (S17) → answer from Atlatica's knowledge graph (chain + owning
    #     desk + document), never live figures. Falls through to normal routing if not grounded.
    prelude_ledger: list[ToolCallRecord] = []
    if _is_lineage_context(question):
        lc = await _lineage_context_reply(question, retrieval, correlation_id, prelude_ledger)
        if lc is not None:
            logger.info("route=lineage-context", extra={"correlation_id": correlation_id})
            return lc

    # 2. F2 — ambiguous entity → clarify, never auto-pick.
    _emit("resolving_entities")
    amb = await _detect_ambiguous(question, resolver, retrieval, prelude_ledger)
    if amb is not None:
        logger.info("route=clarify ambiguous=%s", amb[0], extra={"correlation_id": correlation_id})
        return _clarification(amb[0], amb[1], correlation_id, prelude_ledger)

    logger.info("route agents=%s", ",".join(agents), extra={"correlation_id": correlation_id})

    # 3. Run specialists (grounded, tool-first) — in PARALLEL (P45). Each is independent, and each
    #    spends nearly all its time awaiting the model and the gateway, so a cross-domain turn now
    #    costs roughly the slowest specialist instead of the sum. Each runs on its per-request model
    #    selection, defaulting to the configured model (P29).
    #
    #    Isolation: one specialist timing out or raising must not discard the others' completed
    #    work, so each is wrapped individually and degrades into an explicit limitation instead.
    sem = asyncio.Semaphore(MAX_CONCURRENT_SPECIALISTS)  # per-request: never bind a module-level
    #                                                      Semaphore, it would latch onto whichever
    #                                                      event loop touched it first.

    async def _run_one(name: str) -> AgentResult:
        async with sem:
            _emit("agent_started", name)  # inside the semaphore: report running, not queued
            result = await asyncio.wait_for(
                load_agent_module(name).answer(
                    question=question, history=history, llm=llm, model=_model_for(name),
                    correlation_id=correlation_id, gateway=gateway, resolver=resolver,
                    memory_context=memory_context,
                    guard=guard_factory(name) if guard_factory is not None else None,
                ),
                timeout=SPECIALIST_TIMEOUT_SECONDS,
            )
            _emit("agent_finished", name, result.status.value)
            return result

    raw = await asyncio.gather(*(_run_one(n) for n in agents), return_exceptions=True)

    # gather preserves INPUT order regardless of completion order — required, because
    # _sectioned_narrative zips agents with results positionally, _merge flattens claims in
    # results order, and the API reads claims[0].as_of_date.
    results: list[AgentResult] = []
    for name, outcome in zip(agents, raw, strict=True):
        if isinstance(outcome, asyncio.CancelledError):
            # The client hung up / the user pressed Stop. gather(return_exceptions=True) captures a
            # child's CancelledError instead of propagating it; re-raise, or a cancelled turn would
            # masquerade as every specialist "failing".
            raise outcome
        if isinstance(outcome, BaseException):
            logger.info("specialist failed name=%s err=%s", name, type(outcome).__name__,
                        extra={"correlation_id": correlation_id})
            _emit("agent_finished", name, AgentStatus.FAILED.value)
            results.append(_failed_specialist(name, outcome, correlation_id))
        else:
            results.append(outcome)

    # 4. Single-domain: the specialist already did the domain work and wrote the answer. Keep its
    #    (richer) narrative; when Atlatica is reachable and there are grounded claims, weave in brief
    #    knowledge context (definitions/lineage/data-quality) and credit it in provenance. With
    #    retrieval absent this is a pure pass-through (unchanged behaviour). Conversational / REFUSED
    #    / claim-less turns always pass through.
    if len(results) == 1:
        r = results[0]
        # Recorded before the relabel below erases which specialist actually ran (P58).
        r.agents_consulted = [AgentConsulted(agent=agents[0], status=r.status)]
        r.agent = "orchestrator"
        if r.claims and retrieval is not None:
            _emit("synthesizing")
            ledger = list(r.tool_calls)
            narrative, atlatica_claims = await _enrich_single(llm, orch_model, question, r,
                                                              retrieval, ledger)
            r.tool_calls = ledger
            if narrative:
                r.narrative = narrative
            if atlatica_claims:
                r.claims = list(r.claims) + atlatica_claims
        return r

    # 5. Cross-domain: orchestrator synthesizes ONE grounded answer from the specialists' claims.
    _emit("synthesizing")
    return await _merge(results, question, correlation_id, agents, llm, orch_model, retrieval)
