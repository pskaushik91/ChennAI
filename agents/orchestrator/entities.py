"""F2 — an ambiguous business alias gets a clarification, never an auto-pick (refactor plan T5.3).

Ambiguity is detected by the canonical resolver and confirmed through Atlatica retrieval when it is
reachable (layering rule 2): retrieval may supply the candidates, or disambiguate the alias itself.
"""

from __future__ import annotations

from chennai_platform.contracts import AgentErrorCode, AgentResult, AgentStatus, ToolCallRecord
from chennai_platform.contracts.retrieval import ResolvedEntity

from agents._runtime import RegistryResolver
from agents._runtime.retrieval_client import RetrievalClient
from agents._runtime.tools import RuntimeTool
from agents.domain.tool_names import KnowledgeTool


async def detect_ambiguous(question: str, resolver: RegistryResolver,
                           retrieval: RetrievalClient | None,
                           out_ledger: list[ToolCallRecord] | None = None,
                           ) -> tuple[str, list[dict]] | None:
    """``(alias, candidates)`` for the first ambiguous alias in ``question``, else None."""
    hits = resolver.find_ambiguous(question)
    if not hits:
        return None
    alias, candidates = hits[0]
    if retrieval is None:
        return alias, candidates
    res = await retrieval.resolve_entity(alias)
    # A real call against a real service (P58). A clarification turn produces no claims, so
    # without this the audit would show an empty ledger for a turn that genuinely looked.
    if out_ledger is not None:
        out_ledger.append(ToolCallRecord(
            agent="orchestrator", tool=KnowledgeTool.RESOLVE_ENTITY, kind="knowledge",
            arguments={"alias": alias}, ok=res is not None,
            error_code=None if res is not None else AgentErrorCode.RETRIEVAL_NO_RESULT))
    if res and res.status == "AMBIGUOUS":
        candidates = [{"counterparty_id": c.counterparty_id, "display_name": c.display_name}
                      for c in res.candidates] or candidates
    elif res and res.status == "RESOLVED":
        return None  # retrieval disambiguated it
    return alias, candidates


def resolve_mentions(question: str, resolver: RegistryResolver,
                     out_ledger: list[ToolCallRecord]) -> dict[str, ResolvedEntity]:
    """Resolve every unambiguous counterparty named in ``question``, in code, once (T7.3, P74).

    Each resolution is recorded as a ``resolve_counterparty`` ledger entry made by the
    orchestrator, so the grounding audit shows it exactly as if a specialist had called the tool.
    """
    out: dict[str, ResolvedEntity] = {}
    for alias, cid in resolver.find_resolved(question):
        out[alias] = ResolvedEntity(counterparty_id=cid, display_name=resolver.display_name(cid) or cid)
        out_ledger.append(ToolCallRecord(agent="orchestrator", tool=RuntimeTool.RESOLVE, kind="runtime",
                                         arguments={"name": alias}, ok=True))
    return out


def clarification(alias: str, candidates: list[dict], correlation_id: str,
                  ledger: list[ToolCallRecord] | None = None) -> AgentResult:
    """The question back to the user, listing every candidate. Carries no claims."""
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
