// Content for the "Data Grounding" overlay — a top-down flowchart of HOW ChennAI keeps every figure
// rooted in real underlying-system data and does NOT hallucinate. It is framed as the lifecycle of a
// single question (understand → fetch → reason → answer), so the flow connectors represent real order
// and each mechanism lands where it actually fires. Documentation only; reads nothing from the backend.
// Every claim below reflects the real implementation (files cited in comments). Blocks reuse the
// ArchBlock shape so they render through the shared arch-* UI. All data is fictional demo material.
import type { ArchBlock, ArchLayer } from "./architecture";

// ── Layer 1 — Understand the question first ─────────────────────────────────────────────────────
const PRE_GROUNDING: ArchBlock = {
  id: "ground-resolve",
  label: "Resolve meaning first",
  chip: "entity resolution",
  accent: "blue",
  summary: "A business name becomes a canonical ID before any data call — Atlatica gives meaning, not figures.",
  detail: [
    "Before a single number is fetched, the question is grounded semantically: aliases like \"Goldman\" are",
    "resolved to a canonical counterparty ID, and definitions/lineage come from the Atlatica knowledge layer.",
    "Atlatica returns MEANING and STRUCTURE only — it never returns a live metric value, so it can't be a",
    "source of invented figures. Ambiguous names are never silently auto-picked; the user is asked to clarify.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "Atlatica retrieval — definitions, lineage, entity resolution (no live values)",
        "resolve_counterparty runtime tool — alias → canonical ID",
        "AMBIGUOUS is an explicit result state, never a guess",
        "Two-layer answer: Atlatica = meaning, MCP tools = figures",
      ],
    },
  ],
};

const SCOPED_TOOLS: ArchBlock = {
  id: "ground-scope",
  label: "Scoped, self-describing tools",
  chip: "least privilege",
  accent: "blue",
  summary: "Each specialist sees only its domain's tools, each described with explicit \"do NOT use for X\".",
  detail: [
    "A specialist can only discover and invoke the tools for its own domain, which prevents wrong-tool and",
    "cross-domain answers. Every tool description carries positive uses AND explicit \"Do NOT use for X — use Y\"",
    "exclusions, which the model reads to self-select the correct tool.",
    "Honesty note: scoping is a guardrail against accidental misuse — not a security control. ChennAI has no",
    "authentication and the caller's identity is self-declared.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "Per-agent scope matrix at the MCP gateway (AGENT_SCOPES)",
        "Server-side scope check on every invocation (ScopeError)",
        "Tool descriptions with explicit exclusions guide selection",
        "Specialists see only their subset; orchestrator sees the catalogue",
      ],
    },
  ],
};

// ── Layer 2 — Get the data, tool-first ──────────────────────────────────────────────────────────
const TOOL_FIRST: ArchBlock = {
  id: "ground-toolfirst",
  label: "Tool-first, or nothing",
  chip: "runtime guard",
  accent: "amber",
  summary: "No live figure enters an answer unless a real tool returned it this turn — enforced in code.",
  detail: [
    "Tool-first is runtime code, not just a prompt. A guard records ONLY successful, schema-valid tool results,",
    "and the answer is built strictly from what the guard holds. If nothing was grounded, the agent either",
    "answers conversationally (no figures) or reports an honest limitation — it never falls back to the model's",
    "training knowledge to fill a gap. The guard is an injectable dependency the evaluation suite swaps in to",
    "prove the agent cannot invent data.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "ToolFirstGuard records only ok + schema-valid results",
        "Result builder emits claims only from grounded data",
        "No grounded data → conversational reply or limitation",
        "Never falls back to LLM memory for a live figure",
      ],
    },
  ],
};

const COMPLETE_DATA: ArchBlock = {
  id: "ground-complete",
  label: "Complete data, no truncation",
  chip: "no pre-ranking",
  accent: "amber",
  summary: "Analytical tools return the entire relevant dataset, so a partial view can't mislead the model.",
  detail: [
    "For any ranking, average, count, filter, or segment, the data tool returns the COMPLETE relevant dataset —",
    "never a truncated, paginated, or pre-ranked subset — and the model analyses the full rows. The tool inputs",
    "the model sees deliberately expose no truncation or ordering knobs, removing a whole class of \"looked at",
    "the wrong slice\" errors.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "Overview tools return EVERY row (e.g. every counterparty)",
        "No limit/offset/sort knobs on the model-facing inputs",
        "The LLM ranks/aggregates over the full returned rows",
      ],
    },
  ],
};

const SCHEMA_VALIDATION: ArchBlock = {
  id: "ground-schema",
  label: "Schema-validated responses",
  chip: "Pydantic contracts",
  accent: "amber",
  summary: "Every upstream response is validated against a strict contract before an agent ever sees it.",
  detail: [
    "At the gateway, both the typed tool input and the upstream system's response are validated against shared",
    "Pydantic contract models. A schema-invalid upstream response becomes a MALFORMED_UPSTREAM error — it is",
    "never passed through — so the model only ever reasons over well-formed, fully-typed data. Both the stdio",
    "and HTTP transports share one validation core, so guarantees hold regardless of transport.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "Input validated → VALIDATION_ERROR on mismatch",
        "Upstream response validated → MALFORMED_UPSTREAM on mismatch",
        "Every response embeds the mandatory provenance envelope",
        "One shared invoke core across both MCP transports",
      ],
    },
  ],
};

// ── Layer 3 — Reason over it exactly ────────────────────────────────────────────────────────────
const EXACT_MATH: ArchBlock = {
  id: "ground-calculate",
  label: "Exact math, never mental math",
  chip: "calculate tool",
  accent: "amber",
  summary: "All arithmetic runs through one safe evaluator over the real rows — the model never transcribes.",
  detail: [
    "The LLM is not trusted to do arithmetic or copy numbers. Every average, sum, median, count, ratio, and",
    "ranking goes through ONE generic calculate tool that deterministically evaluates an expression over the",
    "actual grounded rows using a safe evaluator (simpleeval — no arbitrary code). This removes both arithmetic",
    "slips and row-selection/transcription errors, so aggregates are exact.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "simpleeval with a fixed whitelist (mean, sum, median, …)",
        "Expressions evaluate over the complete grounded rows",
        "Runs at temperature 0 in a bounded tool loop",
        "Mature library preferred over hand-rolled math",
      ],
    },
  ],
};

const CODE_SEVERITY: ArchBlock = {
  id: "ground-severity",
  label: "Code-computed severity",
  chip: "thresholds in code",
  accent: "amber",
  summary: "WARNING and BREACH are computed from the numbers — never read from the model's wording.",
  detail: [
    "Risk classification is deterministic: WARNING (utilization > 85%) and BREACH (> 100%), and the overall",
    "response severity, are computed in code from the returned numeric values. The word \"BREACH\" appearing in",
    "the narration can never, by itself, create a false breach signal — the flag drives the prose, not the",
    "reverse. The LLM adds insight on top of a classification it did not decide.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "WARNING > 85%, BREACH > 100% computed from values",
        "Response severity derived from claim values (unit %)",
        "Data quality down-ranked to the worst across claims",
        "Severity never parsed from the model's free text",
      ],
    },
  ],
};

// ── Layer 4 — Answer with evidence, or admit the gap ────────────────────────────────────────────
const PROVENANCE: ArchBlock = {
  id: "ground-provenance",
  label: "Provenance on every claim",
  chip: "source · tool · as-of",
  accent: "purple",
  summary: "Each grounded assertion carries its own source system, tool, as-of date, and data-quality state.",
  detail: [
    "Every factual assertion is a structured claim carrying its own source_system, tool, as_of_date, and",
    "data_quality (COMPLETE / PARTIAL / STALE). A free-text-only result is invalid by schema, so an answer",
    "cannot exist without its evidence. The chat UI surfaces this verbatim in the Provenance block on every",
    "factual response — the chain from the sentence you read back to the originating API is always visible.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "Claim requires source_system, tool, as_of_date, data_quality",
        "Free-text-only agent results are schema-invalid",
        "Provenance block shown on every factual answer in the UI",
        "Data quality: COMPLETE | PARTIAL | STALE",
      ],
    },
  ],
};

const LIMITATIONS: ArchBlock = {
  id: "ground-limitations",
  label: "Honest limitations",
  chip: "no fake success",
  accent: "purple",
  summary: "Unavailable, empty, stale, or invalid data is reported precisely — never guessed around.",
  detail: [
    "When a tool errors, is unreachable, returns nothing, or returns invalid data, the agent says exactly which",
    "tool and which source system failed and why, using deterministic error codes — then gently nudges the user",
    "toward an answerable question. A \"cannot answer with grounded data\" state is styled so it never looks like",
    "a successful factual answer, and internal errors are sanitised (no stack traces, no secrets).",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "Deterministic codes: UPSTREAM_UNAVAILABLE, MALFORMED_UPSTREAM, NOT_FOUND …",
        "Limitation names the exact tool + source system + state",
        "Neutral \"limitation\" styling, never a success badge",
        "Internal errors sanitised — no stack traces or secrets",
      ],
    },
  ],
};

const AUDIT: ArchBlock = {
  id: "ground-audit",
  label: "Auditable end-to-end",
  chip: "X-Correlation-ID",
  accent: "purple",
  summary: "One correlation ID threads UI → API → gateway audit → back, so every answer can be traced.",
  detail: [
    "A single X-Correlation-ID is generated at the edge and threaded through the API, the gateway's audit records,",
    "and back to the UI. Every tool invocation is audited, so any figure in any answer can be traced to the exact",
    "call that produced it — the answer is challengeable, not a black box.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "X-Correlation-ID generated/accepted at the API edge",
        "Threaded through every gateway tool-invocation audit record",
        "Returned to and displayed in the UI provenance block",
      ],
    },
  ],
};

// The audit runs after the answer is assembled and before it is shown — so it sits in layer 4,
// beside provenance and limitations, not as a stage of its own.
const INDEPENDENT_CHECK: ArchBlock = {
  id: "ground-evaluator",
  label: "Checked before you see it",
  chip: "grounding audit",
  accent: "purple",
  summary:
    "Every turn is audited against the runtime's own record of what it called — most checks in code, one by a separate model.",
  detail: [
    "The runtime records every tool call as it happens: which agent, which tool, the exact arguments passed, and",
    "whether it succeeded. That ledger is written by the code that makes the calls, never reported by the model —",
    "a model that can invent an answer could equally invent the tool list that \"proves\" it.",
    "Most checks are then computed in code, so they are facts rather than opinions: a tool really ran, every claim",
    "carries provenance, every claim's tool appears in the ledger, and any failed lookup is admitted. A separate",
    "model, on a different provider so nothing reviews its own work, judges the one thing code cannot — whether the",
    "values passed to those tools reflect what you actually asked. Its verdict is advisory: it never edits the",
    "answer, its data-quality state, or its badges. Click Provenance on any reply to open the audit.",
  ],
  lists: [
    {
      title: "How it's enforced",
      items: [
        "Tool-call ledger recorded by the runtime, with arguments",
        "Checks computed in code — facts, not model judgement",
        "A failed check caps the verdict, whatever the model says",
        "Independent model on a second provider (name shown in the audit)",
        "Advisory only — it cannot change the answer or its badges",
        "If the check can't run, the code checks still stand",
      ],
    },
  ],
};

export const GROUNDING_LAYERS: ArchLayer[] = [
  { id: "ground-layer-understand", title: "1 · Understand the question", blocks: [PRE_GROUNDING, SCOPED_TOOLS] },
  { id: "ground-layer-fetch", title: "2 · Get the data, tool-first", blocks: [TOOL_FIRST, COMPLETE_DATA, SCHEMA_VALIDATION] },
  { id: "ground-layer-reason", title: "3 · Reason over it exactly", blocks: [EXACT_MATH, CODE_SEVERITY] },
  { id: "ground-layer-answer", title: "4 · Answer with evidence", blocks: [PROVENANCE, LIMITATIONS, INDEPENDENT_CHECK, AUDIT] },
];

// One-line north-star + honesty caveat, rendered under the flow.
export const GROUNDING_NOTE =
  "The north star: every live-data claim comes from a tool result, or the system says it cannot answer — it " +
  "never fills a gap with model knowledge. No hallucination prevention is absolute; ChennAI relies on explicit " +
  "controls, evidence, provenance, honest failure reporting, and an audit of every turn you can open and read. " +
  "All figures are fictional demo data for " +
  "\"Bank of Madras\".";
