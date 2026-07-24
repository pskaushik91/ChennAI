# platform/security/ — Secret Protection & Safe Configuration

## Purpose & boundary
The POC has **no application authentication** (root §5), so this component's job is narrow and strict: protect secrets (`ChennAI/.env`), provide redaction utilities, validate environment configuration safely, and define the source-control hygiene rules. It also documents which enterprise auth concepts are explicitly out of scope.

## Links
- Parent: [platform/](../CLAUDE.md) · Root: [../../CLAUDE.md](../../CLAUDE.md)
- Sibling dependencies: [shared/](../shared/CLAUDE.md) (config loading uses these validators), [observability/](../observability/CLAUDE.md) (applies the redaction filter).
- Policy source: [docs/governance](../../docs/governance/CLAUDE.md) `secrets-policy.md`.

## Governing source documents
- [Platform documentation](<../../../ChennAI_Credit_Risk_Platform_Documentation.md>) — MadAuth JWT / security perimeter (production concepts; POC decision D5: not implemented)

## What must be built later (ordered)
1. Redaction utility: given any string/dict, masks values of known secret keys (`OPENAI_API_KEY`, `*_TOKEN`, `*_SECRET`, `Authorization`) and any value matching the loaded key. Used by logging and error formatting everywhere.
2. Env validation: assert required vars exist without ever echoing values; error messages name variables only.
3. `.gitignore` guardianship: ensure `ChennAI/.env` (and `*.db` incl. the Atlatica graph store, node_modules, venvs) are ignored **before the first source-control action**; never force-add `.env`.
4. A tiny "no-secrets" test helper used by leak tests across components (asserts a blob contains no secret substrings).

## Non-goals
No JWT, OAuth, MadAuth simulation, user management, TLS, or rate limiting. No creation of replacement keys or hard-coded credentials. Out-of-scope items are future options documented in [docs/governance](../../docs/governance/CLAUDE.md) only.

## Interfaces
Owns: `redact()`, `validate_env()`, `assert_no_secrets(text)`. Consumed by import.

## Data / grounding / security
Owns no data. `ChennAI/.env` is opaque: this component reads variable **presence** via the process environment, never displays values, never copies or rewrites the file.

## Acceptance criteria
- `.env` is git-ignored before the first commit; repository history never contains it (checked at final acceptance).
- Leak tests pass across API responses, logs, error messages, generated docs, and browser-visible content (root §8 items 14–15).
- Redaction catches the configured key even if it appears embedded in a larger string.

## Future test expectations
Deterministic unit tests with fake secrets; project-wide leak assertions wired into [tests/integration](../../tests/integration/CLAUDE.md) and final browser verification. No live LLM needed.

## Assumptions & Phase 5+
Assumption: single local user, loopback-only services — network hardening unnecessary. Phase 5+: MadAuth-style JWT between UI/API/gateway, per-domain credentials on the per-domain MCP split.

## Before changing this component
Weakening any redaction/ignore rule requires a decision-log entry and re-run of all leak tests; check [platform/shared](../shared/CLAUDE.md) and [platform/observability](../observability/CLAUDE.md) integration points.

## Execution & verification
Run unit + leak tests; verify `git check-ignore ChennAI/.env` succeeds (once a repo exists); grep tracked files for the key variable names with values. Complete when all clean.
