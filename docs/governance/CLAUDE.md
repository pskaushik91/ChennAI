# docs/governance/ — Safety, Scope & Fictional-Data Governance

## Purpose & boundary
Documents the POC's safety boundaries, refusal rules, secret-handling policy, and the mapping from the source architecture's enterprise governance concepts (MRM, NAC, LimMon, MadAuth, Quill) to their POC treatment (documented, not implemented). Also owns the fictional-data disclaimer that applies project-wide.

## Links
- Parent: [docs/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Related: [platform/security](../../platform/security/CLAUDE.md) (implements what can be implemented), [agents/](../../agents/CLAUDE.md) (refusal rules per agent).

## Governing source documents
- [Platform documentation](<../../../ChennAI_Credit_Risk_Platform_Documentation.md>) — governance & compliance section
- [Hallucination prevention doc](<../../../ChennAI_hallucination prevention and data grounding.md>) — grounding controls

## What must be built later (ordered)
1. `safety-boundaries.md` — the global refusals: no financial advice, credit decisions, approvals, limit modifications, compliance determinations, market predictions, or autonomous write actions; honest-limitation behaviour on missing/ambiguous data.
2. `fictional-data-notice.md` — "Bank of Madras" and all entities/figures are fictional; real-institution names appear only as entity-resolution aliases (decision D10); no personal data.
3. `enterprise-concepts-map.md` — table mapping MadAuth JWT, Quill, LimMon, MRM/NAC to "production concept — out of POC scope" with the POC substitute (none / no auth / direct REST), per decision D5.
4. `secrets-policy.md` — `.env` handling rules (root §6) restated for implementers.

## Non-goals
No implementation of auth, governance workflows, or approval tracking; no legal/compliance advice.

## Interfaces
Markdown only; cited by agent CLAUDE files for refusal wording.

## Data / grounding / security
This directory defines the policy others implement. It must never contain secret values itself.

## Acceptance criteria
- All four documents exist and are consistent with root §5–§6 and every agent's non-goals.
- The fictional-data notice is linked from the chat UI footer spec ([interfaces/analyst-ui](../../interfaces/analyst-ui/CLAUDE.md)).

## Future test expectations
Evaluation tests ([tests/evaluation](../../tests/evaluation/CLAUDE.md)) exercise the refusal/limitation behaviours documented here.

## Assumptions & Phase 5+
Assumption: documentation-level governance suffices for a local fictional POC. Phase 5+: real authn/z, audit trails per domain (see the MCP per-domain-server evolution path).

## Before changing this component
Loosening any boundary here requires a decision-log entry and synchronized edits to agent and security CLAUDE files. Safety boundaries from root §5 cannot be loosened by this directory.

## Execution & verification
Review each agent spec against `safety-boundaries.md` for contradictions; confirm evaluation tests cover every documented refusal class. Complete when consistent and covered.
