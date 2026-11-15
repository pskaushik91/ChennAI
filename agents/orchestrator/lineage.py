"""The lineage-context path (Phase 4 WS2/S17; refactor plan T5.3).

A provenance question ("where does the FX rate in NSE reporting come from, and which desk owns it")
is answered from Atlatica's knowledge graph — the upstream chain, the owning desk, a related
document — never from live figures. Every claim is tagged to ``atlatica`` and carries no value.

Grounding (BUG-6): the FX sentence on the chain claim is emitted only when both FX nodes appear in
the returned edges; the anchor defaults to the canonical reported metric, never a literal here.
"""

from __future__ import annotations

from chennai_platform.contracts import (
    AgentErrorCode,
    AgentResult,
    AgentStatus,
    Claim,
    DataQuality,
    LineageTraversalResponse,
    ToolCallRecord,
)

from agents._runtime.retrieval_client import RetrievalClient
from agents.domain.tool_names import KnowledgeTool
from data.canonical import default_lineage_anchor

_FX_STEP = "FX Conversion"
_FX_FEED = "FX Rates Feed"
_FX_SENTENCE = (f" The FX rate is applied at the {_FX_STEP} step and sourced from the {_FX_FEED}.")
_DOC_CUES = ("nse", "refresh", "runbook", "reporting")


def is_lineage_context(question: str) -> bool:
    """A provenance/lineage question — answered from Atlatica's knowledge graph, not live figures."""
    q = question.lower()
    if "lineage" in q or "which desk" in q or "what desk" in q or "which document" in q \
            or "what document" in q:
        return True
    return ("where" in q or "trace" in q) and any(c in q for c in
                                                  ("come from", "comes from", "sourced", "originate"))


class _Ledger:
    """The knowledge calls this path really made, in order (P58)."""

    def __init__(self) -> None:
        self.records: list[ToolCallRecord] = []

    def add(self, tool: str, args: dict, ok: bool) -> None:
        # RETRIEVAL_NO_RESULT, not "empty" or "unavailable": `RetrievalClient._get` returns None
        # for a transport failure AND for any non-200, so the two are indistinguishable here.
        # Claiming either would put a guess in the user-facing audit.
        self.records.append(ToolCallRecord(
            agent="orchestrator", tool=tool, kind="knowledge", arguments=args, ok=ok,
            error_code=None if ok else AgentErrorCode.RETRIEVAL_NO_RESULT))


async def _find_anchor(question: str, retrieval: RetrievalClient, ledger: _Ledger) -> str:
    """The Attribute the question is about, else the canonical reported metric."""
    search = await retrieval.search_concepts(question)
    ledger.add(KnowledgeTool.SEARCH, {"query": question}, bool(search and search.items))
    attr = next((m for m in search.items if m.kind == "Attribute"), None) if search else None
    return attr.concept_id if attr else default_lineage_anchor()


def _chain_claim(lin: LineageTraversalResponse) -> Claim:
    """Ordered upstream chain (downstream → upstream), FX sentence only when the chain has both."""
    chain = [lin.edges[0].from_node] + [e.to_node for e in lin.edges]
    ordered = list(dict.fromkeys(chain))
    text = "Lineage (from Atlatica) for the reported figure: " + " ← ".join(ordered) + "."
    if _FX_STEP in ordered and _FX_FEED in ordered:
        text += _FX_SENTENCE
    return Claim(text=text, value=None, unit=None, source_system="atlatica",
                 tool=KnowledgeTool.LINEAGE, as_of_date=lin.as_of_date,
                 data_quality=DataQuality(lin.data_quality))


async def _owner_and_document_claims(retrieval: RetrievalClient, ledger: _Ledger, as_of: str,
                                     dq: DataQuality) -> list[Claim]:
    """Best-effort: the desk and document Atlatica links to the FX/reporting context.

    The lexical matcher keys on single terms, so this searches the anchor term "FX".
    """
    ctx = await retrieval.search_concepts("FX")
    items = ctx.items if ctx else []
    ledger.add(KnowledgeTool.SEARCH, {"query": "FX"}, bool(items))
    desk = next((m for m in items if m.kind == "Desk"), None)
    doc = next((m for m in items if m.kind == "Document"
                and any(w in (m.definition or "").lower() for w in _DOC_CUES)),
               next((m for m in items if m.kind == "Document"), None))
    found = [(desk, "Owning desk"), (doc, "Related document")]
    return [Claim(text=f"{label} (Atlatica): {m.name} [{m.concept_id}].", value=None, unit=None,
                  source_system="atlatica", tool=KnowledgeTool.SEARCH, as_of_date=as_of,
                  data_quality=dq)
            for m, label in found if m]


def _narrative(claims: list[Claim]) -> str:
    return (
        "Here's the grounded lineage from Atlatica:\n\n"
        + "\n".join(f"- {c.text}" for c in claims)
        + "\n\nThese are definitions and lineage from the knowledge graph — for live figures, ask me "
        "for the NSE, FX rate, or RWA directly."
    )


async def lineage_context_reply(question: str, retrieval: RetrievalClient | None,
                                correlation_id: str,
                                out_ledger: list[ToolCallRecord] | None = None) -> AgentResult | None:
    """Answer a lineage-grounded question from the retrieval API (chain + owning desk + document).

    None when retrieval is absent or cannot ground it, so the caller falls back to normal routing.
    """
    if retrieval is None:
        return None
    ledger = _Ledger()
    anchor = await _find_anchor(question, retrieval, ledger)
    lin = await retrieval.lineage(anchor, "upstream")
    ledger.add(KnowledgeTool.LINEAGE, {"concept_id": anchor, "direction": "upstream"},
               bool(lin and lin.edges))
    if not lin or not lin.edges:
        # These calls really executed. Falling through to normal routing must not erase them, or
        # the ledger under-reports on exactly the turns where a lookup came back with nothing.
        if out_ledger is not None:
            out_ledger.extend(ledger.records)
        return None
    chain = _chain_claim(lin)
    claims = [chain] + await _owner_and_document_claims(retrieval, ledger, lin.as_of_date,
                                                        chain.data_quality)
    return AgentResult(agent="orchestrator", status=AgentStatus.OK, claims=claims, warnings=[],
                       limitations=[], correlation_id=correlation_id, narrative=_narrative(claims),
                       tool_calls=ledger.records)
