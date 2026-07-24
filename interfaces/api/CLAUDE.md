# interfaces/api/ — Public ChennAI Query API

## Purpose & boundary
The public FastAPI service (port **8400**) supporting the chat application and automated tests. Accepts a chat message plus conversation context, invokes the [orchestrator](../../agents/orchestrator/CLAUDE.md), and returns the structured grounded response defined by the chat contract. **Phase 1 (root §4):** a minimal version of this API routes chat turns directly to the [NSE/Stress agent](../../agents/nse-stress/CLAUDE.md) behind the *same* chat contract; the orchestrator replaces that route in Phase 2 with no contract change. It is a thin transport/validation layer — no agent logic, no direct tool/LLM calls. The API is not the primary end-user experience; the chat UI is.

## Links
- Parent: [interfaces/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Contract: [platform/contracts](../../platform/contracts/CLAUDE.md) (chat API contract — authoritative) · Observability: [platform/observability](../../platform/observability/CLAUDE.md) · Security: [platform/security](../../platform/security/CLAUDE.md)
- Consumer: [analyst-ui/](../analyst-ui/CLAUDE.md) and [tests/](../../tests/CLAUDE.md)

## Governing source documents
- [Platform documentation](<../../../ChennAI_Credit_Risk_Platform_Documentation.md>) — UI ↔ engine flow (HTTPS/SSE in production; local HTTP here)

## What must be built later (ordered)
1. Endpoints:
   - `POST /api/v1/chat` — request `{message, conversation_id?, history?}`; response per the chat contract: `message_markdown`, structured `provenance[]` (per claim: source_system, tool, as_of_date, data_quality), `source_systems`, `tools_used`, `as_of_date`, `data_quality`, `correlation_id`, `warnings[]`, `limitations[]`, `error_state?`.
   - Optional but preferred: streaming/progress variant (SSE) emitting progress events (e.g. `classifying`, `resolving_entities`, `agent_running:<name>`, `synthesizing`) then the final payload. If not implemented initially, the contract still defines the event shape so the UI can show honest in-progress status via a non-streaming fallback.
   - `GET /health`, `GET /ready` (readiness checks orchestrator wiring + downstream reachability summary).
2. Request validation, input limits, and error mapping: orchestrator failures → structured `error_state` with correlation ID; **never a stack trace or raw payload in the response**.
3. Correlation-ID middleware (accept/generate, return in every response).
4. OpenAPI ownership; API-level tests.

## Non-goals
No auth or user sessions; no synthesis or provenance invention (pass through orchestrator results faithfully); no direct MCP/retrieval/service/LLM access; no UI serving (static hosting belongs to the UI dev setup).

## Conversation memory (per-conversation, libSQL KG)
The API orchestrates per-conversation memory via the [memory/](../../memory/CLAUDE.md) component (a lightweight libSQL knowledge graph). On each `/api/v1/chat` turn it writes the turn + linked entities (canonical registry) + light LLM-extracted facts keyed by `conversation_id`, then retrieves a compact memory context and passes it into the agent call (agents stay pure — memory is orchestration context, like resolved entities). Scope is per-conversation and resets when the UI starts a new chat (fresh `conversation_id`). This replaces the earlier browser-localStorage stopgap (decision P9→P12). The store is server-side but holds only fictional demo conversation data; no secrets, no auth.

## Interfaces
Owns `POST /api/v1/chat` (+ streaming variant) and its OpenAPI. Consumes the orchestrator's chat-turn interface only.

## Data / grounding / security / observability
Owns no data. Grounding duty: refuse to return a response missing mandatory provenance fields (contract validation on the way out). Secrets never appear in responses/logs; leak tests apply. Every request logged with correlation ID and timing.

## Acceptance criteria
- S1 question via `curl` returns a valid chat-contract payload with the grounded answer and full provenance.
- F1–F5 scenarios return honest limitation payloads with `error_state`/`limitations` populated — HTTP 200 with structured limitation for answerable-but-limited cases; structured error codes for transport failures.
- Malformed request → `VALIDATION_ERROR`; orchestrator crash → sanitized `INTERNAL_ERROR` + correlation ID, nothing leaked.
- Outbound responses validate against the contract in tests.

## Future test expectations
API tests (deterministic, orchestrator doubled) for validation/error mapping; integration tests with real orchestrator + doubled LLM; live-LLM smoke (one S1 call end-to-end); browser tests hit it indirectly.

## Phase 3 — SSE streaming + per-agent model pass-through (decisions P28, P29)
- **Build:** add a streaming endpoint (e.g. `POST /api/v1/chat/stream`) emitting ordered progress events — `classifying` → `resolving_entities` → `agent_running:<name>` → `synthesizing` → `final` — via an orchestrator progress callback; keep the non-streaming `POST /api/v1/chat` as the honest fallback. Accept `ChatRequest.agent_models` (agent→model map), **validate against the allowlist** `{gpt-5.4-nano, gpt-5.4-mini}` (else `VALIDATION_ERROR`), and thread it into the orchestrator. Memory orchestration stays in the API (P16).
- **Tests:** SSE yields the ordered event sequence then the final chat payload (LLM double); a disallowed model → `VALIDATION_ERROR`; the per-agent map reaches the orchestrator; non-streaming path unchanged; no secrets in the event stream.
- **Acceptance:** the UI shows live progress then the grounded answer; per-agent model overrides are honored per session; contract + sanitization behaviour preserved.

## Assumptions & Phase 5+
Assumptions: CORS enabled for the local UI origin; request-scoped conversation context is enough. Phase 5+: rate limiting, authn.

## Before changing this component
Chat-contract changes: [platform/contracts](../../platform/contracts/CLAUDE.md) first, then here, then [analyst-ui](../analyst-ui/CLAUDE.md) types and browser tests, then [docs/contracts](../../docs/contracts/CLAUDE.md).

## Execution & verification
Start the full stack; `curl` S1, S2, one cross-domain, and one failure scenario; validate payloads against the contract; check logs for correlation IDs and zero leaks. Complete when API tests and the curl checks pass.
