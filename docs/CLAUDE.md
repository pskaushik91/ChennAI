# docs/ — Project Documentation
> Component of **ChennAI** · map: [root CLAUDE.md](../CLAUDE.md) · records: [decisions](architecture/decisions.md) · [status](implementation-status.md)

## What it is
Human-readable project documentation — the **records** layer of root §9. No runnable code,
schemas-as-code, or data live here.

The two long records open with a **generated index**, so the entry you need is one grep away and the
other 60-odd never load. Never read either end-to-end.

| File | Holds | Load when |
|---|---|---|
| [architecture/decisions.md](architecture/decisions.md) | The running ADR log — root decisions D1–D12 plus every material implementation decision (P1…). **Authoritative**; other files cite it by ID. Opens with an ID → title index. | A `D`/`P` ID needs looking up, or a decision needs recording |
| [implementation-status.md](implementation-status.md) | Current state, then the append-only history: milestones, assumptions, checks run, external blockers (root working protocol). Opens with a section index. | Asking what state the project is in, or what a past increment did |
| [scenarios.md](scenarios.md) | The demo/evaluation scenario catalogue — characteristics and invariants, never fixed figures. | Changing seeds, expectations, or a test's ground truth |
| [contracts/tool-catalogue.md](contracts/tool-catalogue.md) | **Generated** by `scripts/gen_artifacts.py`: every MCP tool with its description, source system, and wrapped route; per-agent scopes; the full REST surface. | Needing a tool's exact name, scope or wrapped route |
| [../CODE_REFACTOR_IMPLEMENTATION_PLAN.md](../CODE_REFACTOR_IMPLEMENTATION_PLAN.md) | The structural review against the coding standards (findings R-01…R-41, defects BUG-1…BUG-12) and the phased refactor plan. **Frozen** point-in-time record (root §9.8), written at `f944fd9`; lives at the repo root. | Executing or reviewing the refactor |
| [../AGENT_CANVAS_IMPLEMENTATION_PLAN.md](../AGENT_CANVAS_IMPLEMENTATION_PLAN.md) | The design and phased task plan for **Agent Canvas** — the agent tree with per-agent model, prompt, tools and settings, saved server-side. §1–§4 are a point-in-time record written at `a8c813d`; §5–§8 are the live task tracker. Lives at the repo root. | Implementing or reviewing Agent Canvas |
| [../scripts/demo-video/README.md](../scripts/demo-video/README.md) | The **product film**: a motion-graphic demo for prospective customers, built from screenshots and responses of the running app and rendered to MP4. Presentation material only; lives under `scripts/` because it is runnable. | Re-rendering or updating the demo video |
| [refactor-baseline.md](refactor-baseline.md) | Every check's pass/fail/skip lists at `f944fd9`, stack up and stack down, plus the browser run — the baseline each refactor phase diffs against (T0.1). **Frozen** (root §9.8). | Judging whether a failure after a refactor step is new |
| `phase-2/3/4-handoff.md` | The per-phase build plans and their end-to-end acceptance records. **Frozen** point-in-time records (root §9.8) — their `root §N` citations refer to the numbering of the day. | Reconstructing why a phase was built the way it was |

## Binding rules
- **Documentation never defines a contract.** The machine-authoritative schemas live in
  [platform/contracts](../platform/CLAUDE.md); if the two disagree, `platform/contracts` wins and the
  doc must be corrected.
- **Never hand-edit a generated file or block.** `contracts/tool-catalogue.md`, the marked block in
  [mcp/CLAUDE.md](../mcp/CLAUDE.md), and the `## Index` blocks in `architecture/decisions.md` and
  `implementation-status.md` are produced by `make gen`, as are the UI's generated files
  (`interfaces/analyst-ui/contract/chat.schema.json`, `src/*.generated.ts`, P71); the contract suite
  fails if they are stale.
  The indexes are parsed from the `## ` headings below them, so **append the entry first, then run
  `make gen`**.
- **All examples are fictional.** Canonical IDs only, from [data/canonical](../data/CLAUDE.md). No
  real bank information, no personal data, and **never** a `.env` value, key, or secret-bearing config
  in any document.
- **Changing a recorded decision means updating everything that cites it** — grep for the ID (`D1`,
  `P37`, …).

## Safety boundaries & governance (the platform's position)
These apply project-wide and cannot be loosened by a document:

- **No financial advice, credit decisions, approvals, limit modifications, market predictions,
  compliance determinations, or autonomous write actions** (root rule 8). On missing or ambiguous
  data, the honest-limitation behaviour applies — never guesswork.
- **Fictional-data notice.** "Bank of Madras" and every entity and figure are invented. Real
  institution names appear **only** as entity-resolution aliases of fictional demo entities (D10).
  The chat UI footer carries this disclaimer.
- **Enterprise auth/governance concepts are production context, not in scope** (D5): MadAuth JWT,
  Quill, and MRM/NAC are documented here and implemented nowhere. ChennAI has no application
  authentication (root rule 10) — which does **not** weaken secret protection (root's LLM
  configuration & secrets rules).
- **A demo sign-in gate is not authentication.** The chat UI's landing page asks for fixed demo
  credentials and sets a `sessionStorage` flag, purely so ChennAI presents a realistic entry point
  (**P48**). It runs entirely in the browser, sends nothing to the API, guards no endpoint, and
  partitions no data. Never describe it as authentication, access control, or a security boundary.
- **Limit monitoring is NOT in that set.** LimMon is a fully implemented component — a running
  simulator on port 8103, `limits.*` gateway tools, and its own specialist agent (decision **P44**).
  Never list it as an out-of-scope governance concept.
- **An Agent Canvas save is a user-initiated configuration change** (**P81**): a person edits an
  agent's model or prompt wording and confirms it. It is not an agent write, not business data, and
  touches no source system; agents stay read-only. Because there is no authentication, anyone who
  can reach the API can make it; `agent_config_writable = false` switches it off per deployment.
- **Scoping is not security.** The gateway's per-agent tool scoping guards against accidental
  out-of-scope tool use by an agent loop; caller identity is self-declared. Never describe it as a
  security control.
- **No claimed hallucination prevention is absolute.** The platform implements explicit controls,
  evidence, provenance, and failure reporting — and says so (root rule 3).

## Verification
Relative links across `docs/**/*.md` resolve; every document opens with what it is and, if it is long
enough to scroll, an index (root §9); `decisions.md` and `implementation-status.md` reflect
the latest build state; every agent's behaviour is consistent with the safety boundaries above; the
evaluation suite covers every documented refusal class; `make gen-check` is clean.

**Phase 5+ (recorded, not scheduled):** a docs site, and generating the remaining contract
documentation from the schema source the way the tool catalogue already is.
