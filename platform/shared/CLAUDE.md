# platform/shared/ — Config, LLM Client & Common Utilities

## Purpose & boundary
The shared utility layer: environment/config loading, the single OpenAI-compatible LLM client factory, correlation-ID generation, money/date formatting helpers, and typed error classes. Every LLM call in the entire POC goes through the client defined here.

## Links
- Parent: [platform/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Sibling dependencies: [contracts/](../contracts/CLAUDE.md) (typed envelopes/errors), [security/](../security/CLAUDE.md) (redaction used by config/logging), [observability/](../observability/CLAUDE.md) (logger integration).
- Consumers: all agents, [mcp/shared-gateway](../../mcp/shared-gateway/CLAUDE.md), [interfaces/api](../../interfaces/api/CLAUDE.md), services, seeds.

## Governing source documents
- [Platform documentation](<../../../ChennAI_Credit_Risk_Platform_Documentation.md>) — LLM-agnostic design (the POC uses this single env-configured OpenAI-compatible client)

## What must be built later (ordered)
1. `load_config()` — reads process env, falling back to `ChennAI/.env` (python-dotenv or equivalent). Required: `OPENAI_API_KEY`, `OPENAI_MODEL`; optional `OPENAI_BASE_URL`. Fail fast with a **redacted** error if required vars are missing. Never store values in module-level globals that could be dumped.
2. `get_llm_client()` — returns an OpenAI-compatible client built solely from config. No hard-coded provider endpoint. Supports an injectable deterministic test double for non-live tests.
3. Correlation-ID helper (`new_correlation_id()`, UUID4) and propagation contract (`X-Correlation-ID`).
4. Formatting helpers: USD stored as numbers; display formatting ($B two decimals per agent rules) provided here so agents/UI stay consistent.
5. Typed error hierarchy aligned with the contract error shape.

## Non-goals
No business logic, prompts, agent loops, HTTP servers, or persistence. No alternative LLM providers hard-wired; no hard-coded model names anywhere — the model comes from config only, and model changes are recorded per root §6.

## Interfaces
Public functions above; consumed by import. Depends on env / `ChennAI/.env` (opaque; never read for display).

## Data / grounding / security
No data ownership. Secrets: values from env are never logged, printed, serialized, or included in exceptions — error messages name the missing variable, never its value. Redaction from [security/](../security/CLAUDE.md) is applied to any config dump.

## Acceptance criteria
- With a fake env, `load_config()` and `get_llm_client()` behave correctly and never leak values in any failure mode (asserted by tests capturing stderr/exception text).
- One bounded live smoke call (owned by [tests/](../../tests/CLAUDE.md)) succeeds through this client using the real `.env` config.

## Future test expectations
Unit tests with fake env vars (never the real key); leak tests asserting no secret substrings in logs/exceptions; live client exercised only via the bounded live-LLM suite.

## Phase 3 — model allowlist + optional embeddings config (decisions P29, P26)
- **Build:** add `ALLOWED_MODELS = {"gpt-5.4-nano", "gpt-5.4-mini"}` (the fixed set the UI may select per agent) and an optional `OPENAI_EMBED_MODEL` for RAGi embeddings — both read from env, secrets never logged. The single OpenAI-compatible client already accepts a per-call model; no new client.
- **Tests:** `load_config()` exposes the allowlist; a model outside it is rejected upstream (API test, P29); embeddings config is optional (absent → lexical-only, deterministic).
- **Acceptance:** allowlist enforced at the API boundary; embeddings used only when configured; `.env` stays opaque (no values logged).

## Assumptions & Phase 5+
Assumption: the `openai` SDK base-URL override is the client mechanism. Phase 5+: retry/budget middleware, broader model routing.

## Before changing this component
Client or config signature changes touch every agent and the API — run agent integration tests and update [agents/](../../agents/CLAUDE.md) consumers plus [docs/contracts](../../docs/contracts/CLAUDE.md) if envelopes change.

## Execution & verification
Run unit + leak tests; run one deterministic agent flow with the test double; confirm via grep that no other module instantiates an LLM client directly. Complete when all pass and the client is the single LLM entry point.
