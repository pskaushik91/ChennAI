# docs/ — Project Documentation Hub

## Purpose & boundary
Human-readable project documentation for the ChennAI POC: architecture records, contract documentation, demo scenarios, and governance/safety notes. Documentation only — no runnable code, schemas-as-code, or data live here.

## Links
- Parent: [Root specification](../CLAUDE.md) (canonical index, build order, global rules)
- Children: [architecture/](architecture/CLAUDE.md) · [contracts/](contracts/CLAUDE.md) · [scenarios/](scenarios/CLAUDE.md) · [governance/](governance/CLAUDE.md)
- Machine-consumed contracts live in [platform/contracts](../platform/contracts/CLAUDE.md); `docs/contracts` documents them, never redefines them.

## Governing source documents
All six workspace-root architecture documents (see [root §2](../CLAUDE.md)); this tree summarizes and interprets them for the POC — it never contradicts them without recording a decision.

## What must be built later (ordered)
1. `docs/architecture/decisions.md` — running ADR-style log of material implementation decisions (required by the root execution protocol).
2. `docs/implementation-status.md` — implementation-status record (milestones, assumptions, checks run, blockers). Created at build start, updated continuously.
3. Child content per the four child CLAUDE.md files, populated as the corresponding components are built.

## Non-goals
- No executable code, OpenAPI files, JSON Schemas, or seed data (those belong to owning components).
- No duplication of child `CLAUDE.md` content — link instead.
- No real bank information; everything is fictional demo material.

## Interfaces
Owns Markdown files only. Consumed by humans and by future Claude Code sessions as project memory.

## Data / grounding / security
No data ownership. Never include `.env` values, keys, or secret-bearing config in any document. All example figures must come from the fictional canonical dataset ([data/canonical](../data/canonical/CLAUDE.md)).

## Acceptance criteria
- `decisions.md` and `implementation-status.md` exist by the end of Phase-1 step 1 (root §4) and are updated through the build.
- Every child directory has current content matching what was actually implemented.
- No secrets or real-world data appear anywhere in `docs/`.

## Future test expectations
Link-check of Markdown files (relative links resolve) as part of the final verification pass. No automated tests otherwise.

## Assumptions & Phase 5+
- Assumption: lightweight Markdown ADRs are sufficient; no docs tooling (MkDocs etc.) in the POC. Phase 5+ could add a docs site.

## Before changing this component
- If you rename/move a doc, fix inbound links from all `CLAUDE.md` files (grep for the filename).
- If a decision recorded here changes a contract, update [platform/contracts](../platform/contracts/CLAUDE.md) and the dependent component CLAUDE files.

## Execution & verification
After populating docs: run a relative-link check across `docs/**/*.md`; confirm `decisions.md` and `implementation-status.md` exist and reflect the latest build state. Complete when all links resolve and content matches the implemented system.
