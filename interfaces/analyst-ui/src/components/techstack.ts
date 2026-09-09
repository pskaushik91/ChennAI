// High-level tech-stack view for the Technical Details overlay — a top-down flowchart of HOW the
// ChennAI platform is built (not what it answers). Documentation only; reads nothing from the
// backend. Blocks reuse the ArchBlock shape so they render through the shared arch-* UI.
import type { ArchBlock, ArchLayer } from "./architecture";

const UI_TECH: ArchBlock = {
  id: "tech-ui",
  label: "Chat UI",
  chip: "React + TypeScript",
  accent: "neutral",
  summary: "Browser chat client (Vite dev server, port 5173).",
  detail: [
    "A single-page chat app that talks only to the public ChennAI API — no business logic client-side.",
    "Renders the grounded answer, its provenance, badges, and live streaming progress.",
  ],
  lists: [
    {
      title: "Stack & libraries",
      items: [
        "React 18 + TypeScript",
        "Vite (dev server + build)",
        "react-markdown + remark-gfm (tables)",
        "SSE (EventSource-style) streaming client",
        "localStorage (per-conversation history + theme)",
        "@axe-core/playwright audited accessibility",
      ],
    },
  ],
};

const API_TECH: ArchBlock = {
  id: "tech-api",
  label: "Public API & Orchestrator",
  chip: "FastAPI (Python)",
  accent: "purple",
  summary: "The one public entry point; hosts the orchestrator (port 8400).",
  detail: [
    "Validates the chat contract, streams progress over SSE, and drives the orchestrator, which",
    "routes to specialists, resolves entities, and merges their grounded claims into one answer.",
  ],
  lists: [
    {
      title: "Stack & techniques",
      items: [
        "FastAPI + Uvicorn (Python 3.14)",
        "Pydantic v2 contracts (shared package)",
        "SSE endpoint + non-streaming fallback",
        "Deterministic keyword routing + LLM router",
        "Code-side claim merge (no re-transcription)",
        "Per-conversation libSQL memory graph",
        "One OpenAI-compatible LLM client (a second for the audit)",
      ],
    },
  ],
};

const AGENTS_TECH: ArchBlock = {
  id: "tech-agents",
  label: "Specialist sub-agents ×6",
  chip: "tool-first loop",
  accent: "blue",
  summary: "NSE/Stress, LimMon, JIRA, Capital & RWA, GSST/HVAR, Release Notes.",
  detail: [
    "All six share one runtime, so their technical shape is identical — only the domain prompt and",
    "tool scope differ. Each answers only from tool results; figures never come from model memory.",
  ],
  lists: [
    {
      title: "Shared runtime & techniques",
      items: [
        "ReAct-style tool-first loop (Python)",
        "OpenAI-compatible client (per-agent nano/Luna)",
        "MCP tools via stdio (HTTP fallback)",
        "simpleeval `calculate` tool (exact math)",
        "Code-computed WARNING/BREACH thresholds",
        "Structured, provenance-carrying claims",
        "Injectable tool-first grounding guard",
      ],
    },
  ],
};

const MCP_TECH: ArchBlock = {
  id: "tech-mcp",
  label: "MCP Gateway",
  chip: "MCP stdio + HTTP",
  accent: "purple",
  summary: "The only agent-facing adapter to the source systems (22 tools).",
  detail: [
    "Wraps the six REST systems as namespaced, schema-validated tools over TWO transports that share",
    "one execution core, so payloads are byte-identical. Enforces per-agent scope; validates every",
    "upstream response before returning it.",
  ],
  lists: [
    {
      title: "Stack & techniques",
      items: [
        "Official `mcp` Python SDK — stdio (JSON-RPC) server",
        "FastAPI HTTP tool surface (for tests)",
        "Shared invoke core → HTTP↔stdio parity",
        "httpx client to the REST services",
        "Pydantic input/output schema validation",
        "Domain- + tool-level scope guard",
      ],
    },
  ],
};

const SERVICES_TECH: ArchBlock = {
  id: "tech-services",
  label: "Source systems ×5",
  chip: "FastAPI + SQLite",
  accent: "amber",
  summary: "MadRisk Credit, Stress Analyzer, LimMon, Marina, Work-management.",
  detail: [
    "Five near-identical REST simulators, each a standalone FastAPI process with its OWN private",
    "SQLite database — deliberately unaware of agents, MCP, and LLMs.",
  ],
  lists: [
    {
      title: "Shared service scaffold",
      items: [
        "FastAPI + Uvicorn (one process each)",
        "One private SQLite DB per service",
        "Deterministic seed loaders",
        "Response envelope + as-of semantics",
        "Correlation-ID middleware + fault hook",
        "Schema-validated, read-only endpoints",
      ],
    },
  ],
};

const ATLAS_TECH: ArchBlock = {
  id: "tech-atlas",
  label: "Atlas / Lineage",
  chip: "FastAPI + SQLite",
  accent: "amber",
  summary: "Metadata & lineage source system (port 8105).",
  detail: [
    "A REST simulator like the others, but with a dual role: it serves metadata/lineage tools AND is",
    "the offline source that Atlatica ingests to build its knowledge graph.",
  ],
  lists: [
    {
      title: "Stack & data served",
      items: [
        "FastAPI + private SQLite",
        "Definitions, entity/alias mappings, lineage edges",
        "Data-quality + AI-variance inputs",
        "Enriched graph nodes/edges (desks, docs, FX feed)",
      ],
    },
  ],
};

const ATLATICA_TECH: ArchBlock = {
  id: "tech-atlatica",
  label: "Atlatica (knowledge)",
  chip: "libSQL graph + RAGi",
  accent: "purple",
  summary: "Semantic knowledge & lineage layer (retrieval on port 8200).",
  detail: [
    "Not a source system — a knowledge graph built (offline) from Atlas and queried at runtime for",
    "meaning, entity resolution, and multi-hop lineage. Returns context, never live figures.",
  ],
  lists: [
    {
      title: "Stack & techniques",
      items: [
        "libSQL graph store (nodes/edges)",
        "Recursive-CTE lineage traversal",
        "RAGi embeddings + deterministic lexical fallback",
        "AI-variance anomaly detection",
        "Incremental ingestion (delta ≡ full)",
        "FastAPI retrieval service",
      ],
    },
  ],
};

const EVALUATOR_TECH: ArchBlock = {
  id: "tech-evaluator",
  label: "Grounding evaluator",
  chip: "second provider",
  accent: "purple",
  summary: "Audits each turn: checks computed in Python, one judgement from an independent model.",
  detail: [
    "Runs after the answer is assembled. The runtime records every tool call with its arguments as it happens,",
    "and Python computes the falsifiable checks from that ledger — no model needed, so they cost nothing and",
    "cannot be wrong. A separate model, reached through the same OpenAI-compatible client but a different",
    "provider and API key, answers only what code cannot: whether the arguments match the question. Keeping the",
    "prompt to what it actually needs took the check from ~25s to a few seconds.",
  ],
  lists: [
    {
      title: "How it's built",
      items: [
        "Tool-call ledger recorded in the agent runtime (Python)",
        "Deterministic checks in code — no model call",
        "Second OpenAI-compatible client, separate key + endpoint",
        "JSON-mode reply parsed into a Pydantic contract",
        "Bounded timeout; on failure the code checks still ship",
        "Model name from config/models.toml, shown in the audit",
      ],
    },
  ],
};

export const TECH_LAYERS: ArchLayer[] = [
  { id: "tech-layer-ui", title: "Interface", blocks: [UI_TECH] },
  { id: "tech-layer-api", title: "API & orchestration", blocks: [API_TECH] },
  { id: "tech-layer-agents", title: "Specialist sub-agents", blocks: [AGENTS_TECH] },
  { id: "tech-layer-evaluator", title: "Grounding audit", blocks: [EVALUATOR_TECH] },
  { id: "tech-layer-mcp", title: "Tool gateway", blocks: [MCP_TECH] },
  { id: "tech-layer-data", title: "Data & knowledge layer", blocks: [SERVICES_TECH, ATLAS_TECH, ATLATICA_TECH] },
];

// One-line note about the code every Python component shares (rendered under the flow).
export const TECH_PLATFORM_NOTE =
  "Cross-cutting chennai_platform package (imported by every Python component): Pydantic contracts, " +
  "OpenAI-compatible LLM clients configured from env + a committed models file, structured logging, " +
  "and secret redaction.";
