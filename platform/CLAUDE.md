# platform/ — Cross-Cutting Python Foundations
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](../docs/architecture/decisions.md) · [status](../docs/implementation-status.md)

## What it is
The one installable package (`chennai_platform`) every backend component imports — the only code any
two components may both depend on. Four subpackages:

- **`contracts/`** — the machine-authoritative definition of every shape that crosses a component
  boundary. **The highest-blast-radius component in the repo.**
- **`shared/`** — config loading, the single OpenAI-compatible LLM client, correlation IDs, money/date
  formatting, the reporting `calendar`, typed errors.
- **`observability/`** — structured JSON logging, correlation-ID middleware, tool-call audit records.
- **`security/`** — secret redaction, env validation, `assert_no_secrets` for leak tests.

No FastAPI apps, routes, agents, MCP servers, business logic, or DB access live here, and platform
code never re-exports component code.

## Binding rules

### Contracts are the single source of truth
If a shape crosses a component boundary it is defined **here and only here** — nowhere else.
Duplicating a schema in a service, agent, or the UI is a defect; the final-acceptance grep checks it.

- **Envelope**, on every data-bearing response: `source_system`, `as_of_date` (ISO date),
  `data_quality` (`COMPLETE|PARTIAL|STALE`), `correlation_id`. Money is **numeric USD** — never a
  formatted string like `"2.09B"`. Phase-4 FX fields are additive; USD stays the reporting and
  threshold currency.
- **Error shape**, on all REST + MCP:
  `{"error": {"code", "message", "correlation_id", "details"}}` with deterministic codes
  (`NOT_FOUND`, `VALIDATION_ERROR`, `UPSTREAM_UNAVAILABLE`, `MALFORMED_UPSTREAM`, `STALE_DATA`,
  `AMBIGUOUS_ENTITY`, `INTERNAL_ERROR`).
- **REST conventions:** base path `/api/v1`, `GET /health` (liveness) + `GET /ready` (readiness incl.
  DB check) outside it, `limit`/`offset` + `total` pagination, filtering by canonical IDs and dates.
- **Agent-result schema:** `{agent, status: OK|PARTIAL|FAILED|REFUSED, claims: [{text, value?,
  source_system, tool, as_of_date, data_quality}], warnings, limitations, correlation_id}` —
  per-claim provenance is mandatory. A free-text-only result is invalid.
- **Validation is a grounding mechanism.** A response that fails validation is malformed upstream
  data, surfaced as a limitation — never silently coerced.
- **Additive changes preferred:** new fields optional, so existing consumers keep validating.

### Secrets
`ChennAI/.env` is opaque (root's LLM configuration & secrets rules). Values from env are never logged, printed, serialized, or
included in an exception — error messages name the missing *variable*, never its value. Redaction is
applied to every log record, not assumed. `redact()` must catch the configured key even when embedded
in a larger string. `.env` and `*.db` stay git-ignored; never force-add.

### LLM access
`get_llm_client()` / `get_async_llm_client()` (its `AsyncOpenAI` twin, used on the async agent/API
path — P45) are the **only** LLM entry points in the entire platform. Both build from config alone: no
hard-coded provider endpoint, no hard-coded provider key, and no hard-coded model **default** anywhere
— the default model comes from `OPENAI_MODEL` only. Both set a bounded per-request
timeout (`LLM_TIMEOUT_SECONDS`, default 60) — the SDK default of 600 s lets one stalled provider call
outlast a whole specialist budget (observed live, P45). `ALLOWED_MODELS = {gpt-5.4-nano,
gpt-5.6-luna}` is the fixed set the UI may select per agent; the API enforces it at its boundary
(P29, P50). Deterministic test doubles are injectable for non-live tests.

`model_call_kwargs(model)` lives here too, beside the factories: provider **capability quirks** for
allow-listed models, applied at every `chat.completions.create()` call site in the repo. It returns a
fresh dict, and `{}` for any model not in its table — so unlisted models, including whatever
`OPENAI_MODEL` is, behave exactly as before. It exists because `gpt-5.6-luna` rejects function tools
on `/v1/chat/completions` unless `reasoning_effort="none"` is sent explicitly (P50). This is an
allow-list-scoped capability fact, the same sanctioned category as `ALLOWED_MODELS` — **not** a model
default, and it must never leak a model name into a config dump (`OPENAI_MODEL` is in
`SECRET_ENV_KEYS`, so keep the table out of `redact_config()` payloads).

## Interfaces
Owns the Pydantic v2 models (which double as the JSON-Schema source), `load_config()`,
`get_llm_client()` / `get_async_llm_client()`, `new_correlation_id()`, formatting helpers,
`get_logger()`, correlation middleware, audit logging, `redact()`, `validate_env()`,
`assert_no_secrets()`. Consumed by import only — by every service, the gateway, all agents,
retrieval, the public API, seeds, and the test suites.

Correlation-ID header: `X-Correlation-ID`, accepted or generated, returned on every response.

## Verification
Type check + unit tests (config with fake env, redaction, envelope validation, leak tests asserting
no secret substrings in logs or exception text), then the full [contract suite](../tests/CLAUDE.md) —
which is effectively this component's acceptance test. One correlation ID must trace a chat question
end-to-end (UI → API → orchestrator → agent → MCP tool → service), and every MCP tool call must
produce exactly one audit record.

**Before changing:** any schema change is a breaking-change candidate for every consumer. Identify
them all (services, gateway, agents, retrieval, API, UI types, tests), update them together, rerun
the full contract suite, and log it in `docs/architecture/decisions.md`.

**Phase 5+ (recorded, not scheduled):** versioned per-contract packaging, retry/budget middleware,
OpenTelemetry, per-domain audit stores when the MCP servers split.
