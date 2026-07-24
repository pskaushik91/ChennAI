# interfaces/ — User-Facing Surfaces

## Purpose & boundary
The two user-facing components: the public **ChennAI query API** ([api/](api/CLAUDE.md)) and the **chat web application** ([analyst-ui/](analyst-ui/CLAUDE.md)) — the POC's final product. Strict layering (root rule 2): the UI calls **only** the public API; the API invokes **only** the orchestrator (Phase 1: the NSE/Stress agent directly, behind the same contract — root §4). Neither touches services, datastores, MCP tools, or LLM providers directly.

## Links
- Parent: [Root specification](../CLAUDE.md)
- Children: [api/](api/CLAUDE.md) · [analyst-ui/](analyst-ui/CLAUDE.md)
- Upstream: [agents/orchestrator](../agents/orchestrator/CLAUDE.md) · Contract: [platform/contracts](../platform/contracts/CLAUDE.md) chat API contract

## Governing source documents
- [Platform documentation](<../../ChennAI_Credit_Risk_Platform_Documentation.md>) — chat-based UX (`madrisk-agent-ui` → POC `analyst-ui`, decision D7)

## What must be built later (ordered)
1. [api/](api/CLAUDE.md) — minimal version in Phase 1 (direct NSE/Stress route); full version in Phase 2 after the orchestrator works (root §4).
2. [analyst-ui/](analyst-ui/CLAUDE.md) — minimal page in Phase 1 after the API contract is live; polished application in Phase 2 (root §4).

## Non-goals
No authentication, multi-user features, or production chat-history storage (POC scope); no business logic in either surface — they transport and present orchestrator results.

## Interfaces / data / security
The chat API contract (in [platform/contracts](../platform/contracts/CLAUDE.md)) is the single seam between the two children. No secrets in responses, logs, or browser-visible content — leak tests apply to both.

## Acceptance criteria
Both children meet their own criteria; the layering rule holds (grep: no service/gateway/datastore/LLM imports or URLs in interface code other than the public API base URL in the UI).

## Future test expectations
API tests ([tests/integration](../tests/integration/CLAUDE.md)), UI component tests, and the end-to-end browser suite (root §8) — see children.

## Before changing this component
Contract changes flow: platform/contracts → api → analyst-ui → browser tests → docs/contracts.

## Execution & verification
Verified through the children plus the layering grep. Complete when browser acceptance (root §8 items 6–14) passes.
