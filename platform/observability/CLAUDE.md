# platform/observability/ — Logging, Correlation & Audit Trail

## Purpose & boundary
Structured logging and request-tracing utilities used by every backend component: JSON logs, correlation-ID propagation, tool-call audit records, and timing. Makes the system observable, monitorable, and debuggable per the source architecture's first principles. Utilities only — no dashboards, no external telemetry backends.

## Links
- Parent: [platform/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Sibling dependencies: [security/](../security/CLAUDE.md) (redaction filter applied to every log record), [contracts/](../contracts/CLAUDE.md) (correlation-ID field, audit record shape).

## Governing source documents
- [Platform documentation](<../../../ChennAI_Credit_Risk_Platform_Documentation.md>) — "extreme observability, monitorability, debuggability"
- [Hallucination prevention doc](<../../../ChennAI_hallucination prevention and data grounding.md>) — provenance chain must be auditable back to the exact API call

## What must be built later (ordered)
1. `get_logger(component)` — structured JSON logs to stdout with `timestamp, level, component, correlation_id, event, fields`.
2. Correlation middleware helpers for FastAPI: accept/generate `X-Correlation-ID`, bind it to the request context, return it in responses.
3. Tool-call audit logging: every MCP tool execution logs tool name, namespaced domain, caller agent, input summary (redacted), outcome, duration, correlation ID — supporting the future per-domain audit split (MCP evolution path).
4. Timing helpers for agent/orchestrator steps.

## Non-goals
No metrics servers, tracing backends (OTel collectors), log shipping, dashboards, or alerting. No secret values in any log (enforced, not assumed).

## Interfaces
Owns logger/middleware/audit APIs consumed by import in all services, gateway, agents, retrieval, and public API.

## Data / grounding / security
Owns no persistent data (logs go to stdout / local files under the component that runs). Redaction from [security/](../security/CLAUDE.md) is mandatory on every record: no `OPENAI_API_KEY`, bearer tokens, or `.env` contents can appear in logs under any error path.

## Acceptance criteria
- One correlation ID traces a chat question end-to-end: UI request → public API → orchestrator → agent → MCP tool → REST service log lines all share it.
- Every MCP tool call produces exactly one audit record.
- Leak tests prove no secret substrings in logs even on crafted failures.

## Future test expectations
Unit tests for logger/middleware; an integration assertion (in [tests/integration](../../tests/integration/CLAUDE.md)) that correlation IDs propagate across all hops; log-leak checks in final acceptance (root §8 item 15).

## Assumptions & Phase 5+
Assumption: stdout JSON logging is sufficient locally. Phase 5+: OpenTelemetry, per-domain audit stores when MCP servers split.

## Before changing this component
Log-schema changes affect the final-acceptance log checks and any tests parsing logs — update [tests/](../../tests/CLAUDE.md) expectations and `docs/contracts` if the audit record shape changes.

## Execution & verification
Run unit tests; run one seeded end-to-end question and grep logs for a single correlation ID across all components; run the leak test. Complete when the trace is unbroken and clean.
