# platform/ — Cross-Cutting Python Foundations

## Purpose & boundary
Shared Python code that every backend component depends on: canonical contract models, common utilities, the single OpenAI-compatible LLM client, observability helpers, and secret-handling utilities. This is the only code any two components may both import. It contains **no business logic, no service endpoints, no agents**.

## Links
- Parent: [Root specification](../CLAUDE.md)
- Children: [shared/](shared/CLAUDE.md) · [contracts/](contracts/CLAUDE.md) · [observability/](observability/CLAUDE.md) · [security/](security/CLAUDE.md)
- Consumers: everything under [services/](../services/CLAUDE.md), [knowledge/](../knowledge/CLAUDE.md), [mcp/](../mcp/CLAUDE.md), [agents/](../agents/CLAUDE.md), [interfaces/api](../interfaces/api/CLAUDE.md), [data/seeds](../data/seeds/CLAUDE.md), [tests/](../tests/CLAUDE.md).

## Governing source documents
- [Hallucination prevention doc](<../../ChennAI_hallucination prevention and data grounding.md>) — response-envelope fields (source_system, as_of_date, data_quality) that contracts must enforce
- [Platform documentation](<../../ChennAI_Credit_Risk_Platform_Documentation.md>) — LLM-agnostic client principle (the POC uses one env-configured OpenAI-compatible client)

## What must be built later (ordered)
1. `contracts/` package first — everything else depends on it (see [contracts/CLAUDE.md](contracts/CLAUDE.md)).
2. `shared/` — config loading, LLM client, common helpers.
3. `observability/` — structured logging + correlation-ID propagation.
4. `security/` — secret-redaction and env-validation utilities.
5. Package layout expectation when implementation begins: one installable Python package (e.g. `chennai_platform`) with subpackages `contracts`, `shared`, `observability`, `security`; installed editable into each service's environment (or used via a shared workspace layout). No `src/` folders exist yet by design.

## Non-goals
- No FastAPI apps, routes, agents, MCP servers, or DB access here.
- No component may import another component's internals through this package — platform code never re-exports component code.

## Interfaces
Owns: the Python contract models/JSON Schemas, `get_llm_client()`, `load_config()`, `get_logger()`, redaction helpers. Consumed by import only.

## Data / grounding / security
Owns no data and no storage. Defines (in `contracts`) the envelope every data response carries: `source_system`, `as_of_date`, `data_quality (COMPLETE|PARTIAL|STALE)`, `correlation_id`. Config comes only from process env / `ChennAI/.env`; values are never logged (enforced via [security/](security/CLAUDE.md) redaction).

## Acceptance criteria
- All four subpackages import cleanly; type checking passes.
- Every downstream component consumes contracts from here (no duplicated schema definitions elsewhere — verified by grep in final acceptance).
- LLM client works with `OPENAI_API_KEY`/`OPENAI_MODEL`/`OPENAI_BASE_URL` from env without any hard-coded endpoint or key.

## Future test expectations
Fast deterministic unit tests for config loading (with fake env), redaction, envelope validation; no live LLM required except one bounded smoke test owned by [tests/](../tests/CLAUDE.md).

## Assumptions & Phase 5+
Assumption: Pydantic v2 models double as the JSON-Schema source of truth. Phase 3 adds new contract shapes (agent_models, SSE progress, retrieval semantic/variance, WS4 fields) — see `platform/contracts`. Phase 4 (P34): FX/currency + expanded tool-surface shapes (see `platform/contracts`). Phase 5+: publish contracts as a versioned internal package.

## Before changing this component
Any change here is a breaking change candidate for every consumer: run contract tests project-wide, update [docs/contracts](../docs/contracts/CLAUDE.md), and check each child CLAUDE listed above.

## Execution & verification
`pip install -e` the package, run its unit tests and type check, then run the full contract test suite. Complete when all consumers build and contract tests pass against these definitions.
